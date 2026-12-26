from datetime import date
from typing import NamedTuple

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain
from odoo.http import request


class CartOffer(NamedTuple):
    """A "Discount & Loyalty" reward that applies to a cart."""
    reward: models.BaseModel
    # The coupon or loyalty card to claim it with, none for a promotion or a promo code
    card: models.BaseModel
    # What it is worth on the cart, tax included
    value: float

    @property
    def key(self):
        return f'{self.reward.id}-{self.card.id or 0}'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    cart_offer_choice = fields.Selection(
        selection=[
            ('best', "Best offer"),
            ('picked', "Picked by the customer"),
            ('none', "No offer"),
        ],
        default='best',
        copy=False,
    )
    cart_offer_reward_id = fields.Many2one(
        comodel_name='loyalty.reward', ondelete='set null', index='btree_not_null', copy=False,
    )
    cart_offer_card_id = fields.Many2one(
        comodel_name='loyalty.card', ondelete='set null', index='btree_not_null', copy=False,
    )
    # The codes entered by the customer, to keep listing their offers when another one is picked
    cart_entered_rule_ids = fields.Many2many(
        comodel_name='loyalty.rule', relation='sale_order_cart_entered_rule_rel', copy=False,
    )
    cart_entered_coupon_ids = fields.Many2many(
        comodel_name='loyalty.card', relation='sale_order_cart_entered_coupon_rel', copy=False,
    )
    cart_declined_gift_card_ids = fields.Many2many(
        comodel_name='loyalty.card', relation='sale_order_cart_declined_gift_card_rel', copy=False,
    )

    # === OVERRIDES === #

    def _auto_apply_rewards(self):
        """Override of `website_sale_loyalty` to apply the customer's choices, or else the best
        offer and all their gift cards, rather than all the rewards that can be claimed."""
        self.ensure_one()
        reward_lines = self.order_line.filtered('reward_id')
        self._apply_cart_offer()
        self._apply_cart_gift_cards()
        return self.order_line.filtered('reward_id') != reward_lines

    def _try_pending_coupon(self):
        """Override of `website_sale_loyalty`: the code of a shared link is picked like a code that
        the customer enters."""
        code = request and request.session.get('pending_coupon_code')
        if code and (offers := self._enter_cart_offer_code(code)):
            request.session.pop('pending_coupon_code')
            error = self._choose_cart_offer(self._get_best_cart_offer(offers).key)
            return {'error': error} if error else True
        return super()._try_pending_coupon()

    def _cart_update_order_line(self, order_line, quantity, **kwargs):
        """Override of `website_sale`: removing a reward from the cart's lines is declining it."""
        if quantity <= 0 and (program := order_line.reward_id.program_id):
            if program.program_type == 'gift_card':
                self.cart_declined_gift_card_ids |= order_line.coupon_id
            elif not program.is_payment_program:
                self._set_cart_offer_choice('none')
        return super()._cart_update_order_line(order_line, quantity, **kwargs)

    def _get_no_effect_on_threshold_lines(self):
        """Override of `sale_loyalty` to evaluate an offer as if no reward was claimed yet."""
        lines = super()._get_no_effect_on_threshold_lines()
        if self.env.context.get('ignore_claimed_rewards'):
            lines |= self.order_line.filtered('reward_id')
        return lines

    # === DISCOUNT & LOYALTY: ONE OFFER === #

    def _get_cart_offer_lines(self):
        """The lines of the claimed "Discount & Loyalty" rewards."""
        return self.order_line.filtered(
            lambda line: line.reward_id and not line.reward_id.program_id.is_payment_program
        )

    def _get_cart_offer_cards(self):
        """The coupons and loyalty cards the customer can claim an offer with."""
        self.ensure_one()
        cards = (
            self.cart_entered_coupon_ids | self.applied_coupon_ids | self.order_line.coupon_id
        ).filtered(lambda card: card.order_id != self)
        if not self.partner_id.is_public:
            cards |= self.env['loyalty.card'].search([
                ('partner_id', '=', self.partner_id.id),
                ('program_type', 'not in', ('gift_card', 'ewallet')),
            ])
        check_date = self._get_confirmed_tx_create_date()
        return cards.filtered(lambda card: (
            not card.program_id.is_payment_program
            and (not card.expiration_date or card.expiration_date >= check_date)
            # A coupon earned with this order is for the next one
            and (card.order_id != self or card.program_id.is_nominative)
        ))

    def _get_cart_offers(self):
        """The rewards the customer can pick one of, the best first.

        :rtype: list[CartOffer]
        """
        self.ensure_one()
        if not self.order_line.filtered(lambda line: line.product_id and not line.reward_id):
            return []
        cards = self._get_cart_offer_cards()
        entered_rules = self.cart_entered_rule_ids | self.code_enabled_rule_ids
        claimed_programs = self._get_cart_offer_lines().reward_id.program_id
        programs = self.env['loyalty.program'].search(Domain.AND([
            self._get_program_domain(),
            [('program_type', 'not in', ('gift_card', 'ewallet'))],
            Domain.OR([
                [
                    ('trigger', '=', 'auto'),
                    ('applies_on', '!=', 'future'),
                    ('rule_ids.mode', '=', 'auto'),
                ],
                [('program_type', '=', 'promo_code'), ('show_in_cart', '=', True)],
                [('id', 'in', (entered_rules.program_id | cards.program_id).ids)],
            ]),
        ])).filtered(lambda program: (
            not program.limit_usage
            or program in claimed_programs
            or program.total_order_count < program.max_usage
        ))
        points_per_program = self._get_cart_offer_points(programs, entered_rules)

        offers = []
        no_card = self.env['loyalty.card']
        active_products_domain = self.env['loyalty.reward']._get_active_products_domain()
        for program in programs:
            program_cards = cards.filtered(lambda card: card.program_id == program)
            if program_cards:
                if program.applies_on == 'current' and program not in points_per_program:
                    continue  # The cart doesn't meet the coupon's conditions
                points_per_card = {card: card.points for card in program_cards}
                if program.applies_on == 'both':
                    points_per_card = {
                        card: points + points_per_program.get(program, 0)
                        for card, points in points_per_card.items()
                    }
            elif program.program_type == 'coupons' or program.applies_on == 'future':
                continue  # Only with a coupon
            else:
                points_per_card = {no_card: points_per_program.get(program, 0)}

            for card, points in points_per_card.items():
                for reward in program.reward_ids:
                    if points < reward.required_points or (
                        reward.reward_type == 'product'
                        and not reward.filtered_domain(active_products_domain)
                    ):
                        continue
                    value = self._get_cart_offer_value(reward, points)
                    if reward.reward_type == 'discount' and self.currency_id.is_zero(value):
                        continue
                    offers.append(CartOffer(reward, card, value))
        return sorted(offers, key=lambda offer: -offer.value)

    def _get_cart_offer_points(self, programs, entered_rules):
        """The points that the cart gets from each of the programs whose conditions it meets, as if
        the code of the listed programs was entered and no reward was claimed.

        Computed on records in memory: pages that only show the cart don't write on it.

        :rtype: dict[loyalty.program, float]
        """
        code_rules = programs.rule_ids.filtered(lambda rule: rule.mode == 'with_code' and (
            rule.program_id.show_in_cart or rule in entered_rules
        ))
        draft_order = self.with_context(ignore_claimed_rewards=True).new(
            {'code_enabled_rule_ids': [Command.set(code_rules.ids)]}, origin=self,
        )
        draft_programs = self.env['loyalty.program'].concat(*(
            program.new(origin=program) for program in programs
        ))
        return {
            program._origin: status['points'][0]
            for program, status in draft_order._program_check_compute_points(draft_programs).items()
            if 'points' in status
        }

    def _get_cart_offer_value(self, reward, points):
        """What a reward is worth on the cart, tax included, if it is the only one claimed."""
        order = self.with_context(ignore_claimed_rewards=True)

        def convert(amount):
            return reward.currency_id._convert(
                amount, self.currency_id, self.company_id, fields.Date.today(),
            )

        claim_count = 1 if reward.clear_wallet else points // (reward.required_points or 1)
        max_amount = convert(reward.discount_max_amount) or float('inf')
        if reward.reward_type == 'shipping':
            delivery_lines = self.order_line.filtered('is_delivery')
            value = min(sum(delivery_lines.mapped('price_total')), max_amount)
        elif reward.reward_type == 'product':
            product = reward.reward_product_ids[:1]
            value = claim_count * reward.reward_product_qty * self.pricelist_id._get_product_price(
                product, 1.0, currency=self.currency_id,
            )
        else:
            if reward.discount_applicability == 'order':
                discountable, _per_tax = order._discountable_order(reward)
            elif reward.discount_applicability == 'cheapest':
                discountable, _per_tax = order._discountable_cheapest(reward)
            else:
                discountable, _per_tax = order._discountable_specific(reward)
            discountable = discountable or 0
            if reward.discount_mode == 'percent':
                value = discountable * reward.discount / 100
            elif reward.discount_mode == 'per_order':
                value = convert(reward.discount)
            else:
                value = convert(reward.discount * claim_count * reward.required_points)
            value = min(value, discountable, max_amount)
        return self.currency_id.round(value)

    def _get_best_cart_offer(self, offers):
        """The offer worth the most, the claimed one if it's worth as much as another."""
        return max(
            offers, key=lambda offer: (offer.value, self._is_cart_offer_claimed(offer)), default=None,
        )

    def _is_cart_offer_claimed(self, offer):
        return any(
            line.reward_id == offer.reward and (not offer.card or line.coupon_id == offer.card)
            for line in self._get_cart_offer_lines()
        )

    def _set_cart_offer_choice(self, choice, offer=None):
        self.write({
            'cart_offer_choice': choice,
            'cart_offer_reward_id': offer.reward.id if offer else False,
            'cart_offer_card_id': offer.card.id if offer else False,
        })

    def _apply_cart_offer(self):
        """Claim the offer the customer picked while it applies, or else the best one, and no
        other."""
        self.ensure_one()
        offers = [] if self.cart_offer_choice == 'none' else self._get_cart_offers()
        # A reward to choose a product for is only claimed when the customer picks it
        candidates = [offer for offer in offers if not offer.reward.multi_product]
        candidates.sort(key=lambda offer: (-offer.value, not self._is_cart_offer_claimed(offer)))
        if self.cart_offer_choice == 'picked':
            picked = [
                offer for offer in offers
                if offer.reward == self.cart_offer_reward_id and offer.card == self.cart_offer_card_id
            ]
            candidates = picked + [offer for offer in candidates if offer not in picked]

        claimed = {(line.reward_id, line.coupon_id) for line in self._get_cart_offer_lines()}
        for offer in candidates:
            if len(claimed) == 1 and self._is_cart_offer_claimed(offer):
                return
            if not self._claim_cart_offer(offer):
                return
        if lines := self._get_cart_offer_lines():
            lines.unlink()
            self._update_programs_and_rewards()
            self._update_free_over_delivery()

    def _claim_cart_offer(self, offer, product=None):
        """Claim an offer in place of the claimed one.

        :return: The reason why it can't be claimed, if so.
        :rtype: str | None
        """
        self._get_cart_offer_lines().unlink()
        # Gives back the points of the rewards removed
        self._update_programs_and_rewards()

        program = offer.reward.program_id
        if program.trigger == 'with_code':
            entered_rules = self.cart_entered_rule_ids | self.code_enabled_rule_ids
            codes = [offer.card.code] if offer.card else program.rule_ids.filtered(
                lambda rule: rule.mode == 'with_code'
                and (program.show_in_cart or rule in entered_rules)
            ).mapped('code')
            # Checks the usage limit, against other customers claiming it at the same time
            statuses = [self._try_apply_code(code) for code in codes]
            if all('error' in status for status in statuses):
                return statuses[0]['error'] if statuses else _("This offer is not available.")
        elif offer.card and not program.is_nominative:
            self.applied_coupon_ids |= offer.card

        card = offer.card or self.coupon_point_ids.coupon_id.filtered(
            lambda coupon: coupon.program_id == program
        )[:1]
        try:
            status = self._apply_program_reward(offer.reward, card, product=product)
        except UserError as error:
            return error.args[0]
        if 'error' in status:
            return status['error']
        # Gift cards pay for what remains after the discount
        self._update_programs_and_rewards()
        self._update_free_over_delivery()

    def _update_free_over_delivery(self):
        """Update the price of a delivery that is free from some amount: the offer claimed changes
        the amount."""
        if not self.carrier_id.free_over:
            return
        rate = self.carrier_id.rate_shipment(self)
        if rate.get('success'):
            self.set_delivery_line(self.carrier_id, rate['price'])
            self._update_programs_and_rewards()
        else:
            self._remove_delivery_line()

    def _choose_cart_offer(self, key, product=None):
        """Claim the offer that the customer picks.

        :param str key: The key of the offer, none for no offer.
        :param product.product product: The free product, for a reward that lets choose it.
        :return: The reason why it can't be claimed, if so.
        :rtype: str | None
        """
        self.ensure_one()
        error = None
        if key:
            offer = next((offer for offer in self._get_cart_offers() if offer.key == key), None)
            error = self._claim_cart_offer(offer, product) if offer else _(
                "This offer is no longer available for your cart."
            )
            if not error:
                self._set_cart_offer_choice('picked', offer)
        else:
            self._set_cart_offer_choice('none')
        self._auto_apply_rewards()
        return error

    def _enter_cart_offer_code(self, code):
        """List the offers of a promo code or a coupon that the customer enters.

        :return: Its offers. None if it isn't the code of an offer, or doesn't apply to the cart.
        :rtype: list[CartOffer]
        """
        self.ensure_one()
        rule = self.env['loyalty.rule'].search(Domain.AND([
            self._get_trigger_domain(), [('mode', '=', 'with_code'), ('code', '=', code)],
        ]), limit=1)
        card = self.env['loyalty.card']
        if not rule:
            card = card.search([
                ('code', '=', code), ('program_type', 'not in', ('gift_card', 'ewallet', 'loyalty')),
            ], limit=1)
        if not rule and not card:
            return []

        entered = {
            'cart_entered_rule_ids': self.cart_entered_rule_ids,
            'cart_entered_coupon_ids': self.cart_entered_coupon_ids,
        }
        self.cart_entered_rule_ids |= rule
        self.cart_entered_coupon_ids |= card
        offers = [
            offer for offer in self._get_cart_offers()
            if offer.reward.program_id == (rule or card).program_id
            and (not card or offer.card == card)
        ]
        if not offers:
            self.write(entered)
        return offers

    # === GIFT CARDS: ANY NUMBER === #

    def _get_cart_gift_card_lines(self):
        return self.order_line.filtered(
            lambda line: line.reward_id.program_id.program_type == 'gift_card'
        )

    def _get_cart_gift_cards(self):
        """The gift cards the customer can use: their own and those whose code they entered. The
        ones to use first come first: those that expire first, then those with the least left."""
        self.ensure_one()
        cards = (
            self._get_cart_gift_card_lines().coupon_id
            | self.applied_coupon_ids.filtered(lambda card: card.program_type == 'gift_card')
            | self.cart_declined_gift_card_ids
        )
        if not self.partner_id.is_public:
            cards |= self.env['loyalty.card'].search([
                ('partner_id', '=', self.partner_id.id),
                ('program_type', '=', 'gift_card'),
                ('points', '>', 0),
            ])
        check_date = self._get_confirmed_tx_create_date()
        programs = cards.program_id.filtered_domain(self._get_program_domain())
        return cards.filtered(lambda card: (
            card.points > 0
            and card.program_id in programs
            and card.program_id.reward_ids
            and card.order_id != self
            and (not card.expiration_date or card.expiration_date >= check_date)
        )).sorted(lambda card: (card.expiration_date or date.max, card.points, card.id))

    def _apply_cart_gift_cards(self):
        """Pay with the gift cards the customer didn't untick, until the order is paid."""
        self.ensure_one()
        declined_lines = self._get_cart_gift_card_lines().filtered(
            lambda line: line.coupon_id in self.cart_declined_gift_card_ids
        )
        if declined_lines:
            declined_lines.unlink()
            self._update_programs_and_rewards()

        cards = (
            self._get_cart_gift_cards()
            - self.cart_declined_gift_card_ids
            - self._get_cart_gift_card_lines().coupon_id
        )
        for card in cards:
            if self.currency_id.compare_amounts(self.amount_total, 0) <= 0:
                break
            self.applied_coupon_ids |= card
            try:
                status = self._apply_program_reward(card.program_id.reward_ids[:1], card)
            except UserError:  # e.g. only gift cards in the cart, that a gift card can't pay for
                status = {'error': True}
            if 'error' in status:
                self.applied_coupon_ids -= card

    def _choose_cart_gift_card(self, card_id, use):
        """Use, or stop using, one of the gift cards listed in the cart."""
        self.ensure_one()
        card = self._get_cart_gift_cards().filtered(lambda card: card.id == card_id)
        if use:
            self.cart_declined_gift_card_ids -= card
        else:
            self.cart_declined_gift_card_ids |= card
        self._auto_apply_rewards()

    # === TEMPLATE VALUES === #

    def _get_cart_offer_choices(self):
        """The offers to list in the order summary."""
        return [{
            'key': offer.key,
            'name': offer.reward.program_id.name,
            'reward': offer.reward,
            'card': offer.card,
            'selected': self._is_cart_offer_claimed(offer),
            # A free product isn't taken off the total
            'amount': offer.value if offer.reward.reward_type != 'product' else 0,
        } for offer in self._get_cart_offers()]

    def _get_cart_gift_card_choices(self):
        """The gift cards to list in the order summary, with the amount of the order each pays."""
        lines = self._get_cart_gift_card_lines()
        return [{
            'card': card,
            'selected': card not in self.cart_declined_gift_card_ids,
            'amount': -sum(lines.filtered(lambda line: line.coupon_id == card).mapped('price_total')),
        } for card in self._get_cart_gift_cards()]

    def _get_cart_wallet_rewards(self):
        """The rewards that keep the "Use" button of `website_sale_loyalty`: the eWallets."""
        rewards_per_card = self._get_claimable_and_showable_rewards()
        return {
            card: rewards for card, rewards in rewards_per_card.items()
            if card.program_type == 'ewallet'
        }
