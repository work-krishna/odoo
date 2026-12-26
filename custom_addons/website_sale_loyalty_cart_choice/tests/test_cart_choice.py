from lxml import html

from odoo import http
from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.website_sale.tests.common import MockRequest
from odoo.addons.website_sale_loyalty_cart_choice.controllers.cart import (
    WebsiteSaleLoyaltyCartChoice,
)
from odoo.addons.website_sale_loyalty_cart_choice.controllers.main import (
    WebsiteSaleLoyaltyCartChoiceCode,
)
from odoo.addons.website_sale_loyalty_cart_choice.tests.common import CartChoiceCommon


@tagged('post_install', '-at_install')
class TestCartChoice(CartChoiceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Sets the type of the routes called directly
        installed_modules = set(cls.env['ir.module.module'].search([
            ('state', '=', 'installed'),
        ]).mapped('name'))
        for _rule in http._generate_routing_rules(installed_modules, nodb_only=False):
            pass

    @staticmethod
    def _visit(cart):
        """What the cart page does when it opens."""
        cart._update_programs_and_rewards()
        cart._auto_apply_rewards()

    def _enter(self, cart, code):
        """Enter a code in the promo code box.

        :return: The error shown, if any."""
        with MockRequest(self.env, website=self.website, sale_order_id=cart.id) as request:
            request.cart = cart
            response = WebsiteSaleLoyaltyCartChoiceCode().pricelist(code)
            return request.session.get('error_promo_code') or (
                'code_not_available' in response.location and 'not_available'
            ) or None

    def _listed(self, cart):
        return [
            (choice['name'], choice['amount'], choice['selected'])
            for choice in cart._get_cart_offer_choices()
        ]

    def _pick(self, cart, program):
        key = next((
            choice['key'] for choice in cart._get_cart_offer_choices()
            if choice['reward'].program_id == program
        ), 'gone')
        return cart._choose_cart_offer(key)

    # === Gift cards === #

    def test_all_gift_cards_used_by_default(self):
        self._create_gift_card(100)
        self._create_gift_card(250)
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 650)
        self.assertEqual(
            [(c['amount'], c['selected']) for c in cart._get_cart_gift_card_choices()],
            [(100, True), (250, True)],
        )

    def test_unticked_gift_card_stays_unused_and_listed(self):
        card = self._create_gift_card(100)
        self._create_gift_card(250)
        cart = self._create_cart()
        self._visit(cart)
        cart._choose_cart_gift_card(card.id, False)
        self.assertEqual(cart.amount_total, 750)
        self._visit(cart)
        self.assertEqual(cart.amount_total, 750, "still unused on the next visit")
        self.assertIn(
            (card, False),
            [(c['card'], c['selected']) for c in cart._get_cart_gift_card_choices()],
        )
        cart._choose_cart_gift_card(card.id, True)
        self.assertEqual(cart.amount_total, 650)

    def test_first_to_expire_used_first_and_others_untouched(self):
        later = self._create_gift_card(900)
        soon = self._create_gift_card(1000, expires_in=5)
        expired = self._create_gift_card(500, expires_in=-1)
        empty = self._create_gift_card(0)
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 0)
        choices = {c['card']: c for c in cart._get_cart_gift_card_choices()}
        self.assertEqual(set(choices), {soon, later})
        self.assertEqual(choices[soon]['amount'], 1000)
        self.assertEqual(choices[later]['amount'], 0, "ticked, but not needed")
        self.assertTrue(choices[later]['selected'])
        self.assertNotIn(expired | empty, cart.order_line.coupon_id)

        cart._cart_add(self.case.id)
        self.assertEqual(cart.amount_total, 0, "the next card pays for the product added")
        choices = {c['card']: c for c in cart._get_cart_gift_card_choices()}
        self.assertEqual(choices[later]['amount'], 100)

    def test_other_customers_gift_card_needs_its_code(self):
        other = self._create_gift_card(100, partner=self.env['res.partner'].create({'name': "O"}))
        cart = self._create_cart()
        self._visit(cart)
        self.assertFalse(cart._get_cart_gift_card_choices())
        cart._choose_cart_gift_card(other.id, True)
        self.assertEqual(cart.amount_total, 1000, "a card that isn't listed can't be chosen")

        self.assertFalse(self._enter(cart, other.code))
        self.assertEqual(cart.amount_total, 900)
        cart._choose_cart_gift_card(other.id, False)
        self.assertEqual(cart.amount_total, 1000)
        self.assertEqual(len(cart._get_cart_gift_card_choices()), 1, "still listed")
        self.assertFalse(self._enter(cart, other.code))
        self.assertEqual(cart.amount_total, 900, "entering the code again ticks it again")

    def test_public_cart_has_no_gift_cards(self):
        self._create_gift_card(100, partner=self.public_partner)
        cart = self._create_cart(partner=self.public_partner)
        self._visit(cart)
        self.assertFalse(cart._get_cart_gift_card_choices())
        self.assertEqual(cart.amount_total, 1000)

    def test_gift_card_not_paid_with_gift_card(self):
        self._create_gift_card(100)
        cart = self._create_cart(self.env.ref('loyalty.gift_card_product_50').sudo())
        total = cart.amount_total
        self._visit(cart)
        self.assertEqual(cart.amount_total, total)

    # === Discount & Loyalty === #

    def test_code_offered_only_when_enabled(self):
        cart = self._create_cart()
        self._visit(cart)
        self.assertFalse(self._listed(cart), "codes stay secret")
        self.assertEqual(cart.amount_total, 1000)
        self.code_10.show_in_cart = True
        self._visit(cart)
        self.assertEqual(self._listed(cart), [("Brand 10%", 100, True)])
        self.assertEqual(cart.amount_total, 900)

    def test_best_offer_selected_and_only_one(self):
        (self.code_10 | self.code_5).show_in_cart = True
        promotion = self._create_discount("Rs 80 off", 80, mode='per_order')
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(self._listed(cart), [
            ("Brand 10%", 100, True), ("Rs 80 off", 80, False), ("Newsletter 5%", 50, False),
        ])
        self.assertEqual(cart.amount_total, 900)

        self.assertFalse(self._pick(cart, self.code_5))
        self.assertEqual(cart.amount_total, 950)
        self.assertFalse(self._pick(cart, promotion))
        self.assertEqual(cart.amount_total, 920)
        self.assertEqual([selected for *_, selected in self._listed(cart)], [False, True, False])
        self._visit(cart)
        self.assertEqual(cart.amount_total, 920, "the customer's pick is kept")

    def test_best_offer_follows_the_cart(self):
        self.code_10.show_in_cart = True
        self._create_discount("Rs 150 off", 150, mode='per_order')
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 850)
        cart._cart_update_line_quantity(cart.order_line.filtered(
            lambda line: line.product_id == self.phone
        ).id, 2)
        self.assertEqual(cart.amount_total, 1800, "10% of 2000 is now worth more than 150")

    def test_no_discount(self):
        self.code_10.show_in_cart = True
        cart = self._create_cart()
        self._visit(cart)
        cart._choose_cart_offer('')
        self.assertEqual(cart.amount_total, 1000)
        self._visit(cart)
        self.assertEqual(cart.amount_total, 1000)
        self.assertEqual(self._listed(cart), [("Brand 10%", 100, False)])

    def test_entered_code_is_picked_and_stays_listed(self):
        promotion = self._create_discount("Rs 80 off", 80, mode='per_order')
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 920)
        self.assertFalse(self._enter(cart, 'NEWS5'))
        self.assertEqual(cart.amount_total, 950, "the code the customer enters replaces it")
        self.assertFalse(self._pick(cart, promotion))
        self.assertEqual(cart.amount_total, 920)
        self.assertEqual(
            self._listed(cart), [("Rs 80 off", 80, True), ("Newsletter 5%", 50, False)],
        )
        self.assertFalse(self._pick(cart, self.code_5))
        self.assertEqual(cart.amount_total, 950)

    def test_wrong_code_keeps_the_choice(self):
        self._create_discount("Rs 80 off", 80, mode='per_order')
        self._create_discount("Case 50%", 50, code='CASE50', rule={
            'product_ids': [Command.set(self.case.ids)],
        })
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(self._enter(cart, 'WRONG'), 'not_available')
        self.assertTrue(self._enter(cart, 'CASE50'), "its conditions aren't met")
        self.assertFalse(cart.cart_entered_rule_ids)
        self.assertEqual(cart.amount_total, 920)

    def test_usage_limit(self):
        self.code_10.write({'show_in_cart': True, 'limit_usage': True, 'max_usage': 1})
        cart, other_cart = self._create_cart(), self._create_cart()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 900)
        self.env.invalidate_all()
        self._visit(other_cart)
        self.assertEqual(other_cart.amount_total, 1000)
        self.assertFalse(self._listed(other_cart))
        self.assertIn("expired", self._enter(other_cart, 'BRAND10'))
        self.env.invalidate_all()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 900, "its own usage doesn't count against a cart")
        cart._choose_cart_offer('')
        self.env.invalidate_all()
        self._visit(other_cart)
        self.assertEqual(other_cart.amount_total, 900, "usage given back")

    def test_brand_discount_ignores_other_products(self):
        self.code_10.write({
            'show_in_cart': True,
            'rule_ids': [Command.update(self.code_10.rule_ids.id, {
                'product_ids': [Command.set(self.phone.ids)],
            })],
            'reward_ids': [Command.update(self.code_10.reward_ids.id, {
                'discount_applicability': 'specific',
                'discount_product_ids': [Command.set(self.phone.ids)],
            })],
        })
        cart = self._create_cart(self.phone | self.case)
        self._visit(cart)
        self.assertEqual(cart.amount_total, 1000)
        cart._cart_update_line_quantity(cart.order_line.filtered(
            lambda line: line.product_id == self.phone
        ).id, 0)
        self.assertEqual(cart.amount_total, 100)
        self.assertFalse(self._listed(cart))

    def test_taxed_products(self):
        vat = self.env['account.tax'].create({'name': "VAT 13%", 'amount': 13})
        self.phone.taxes_id = vat
        self.code_10.show_in_cart = True
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(self._listed(cart), [("Brand 10%", 113, True)])
        self.assertEqual(cart.amount_total, 1017)

    def test_customers_coupon_and_loyalty_points(self):
        coupons = self.Program.create({
            'name': "Coupon 20%", 'program_type': 'coupons', 'applies_on': 'current',
            'trigger': 'with_code', 'rule_ids': [Command.create({'minimum_amount': 500})],
            'reward_ids': [Command.create({
                'discount': 20, 'discount_mode': 'percent', 'discount_applicability': 'order',
            })],
        })
        loyalty = self.Program.create({
            'name': "Points", 'program_type': 'loyalty', 'applies_on': 'both', 'trigger': 'auto',
            'rule_ids': [Command.create({
                'reward_point_mode': 'money', 'reward_point_amount': 0.001,
            })],
            'reward_ids': [Command.create({
                'discount': 300, 'discount_mode': 'per_order', 'discount_applicability': 'order',
                'required_points': 50,
            })],
        })
        coupon, points = self.env['loyalty.card'].create([
            {'program_id': coupons.id, 'partner_id': self.customer.id, 'points': 1},
            {'program_id': loyalty.id, 'partner_id': self.customer.id, 'points': 60},
        ])
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(self._listed(cart), [("Points", 300, True), ("Coupon 20%", 200, False)])
        self.assertEqual(cart.amount_total, 700)
        self.assertFalse(self._pick(cart, coupons))
        self.assertEqual(cart.amount_total, 800)
        self.assertEqual(cart._get_cart_offer_lines().coupon_id, coupon)
        cart.action_confirm()
        self.assertEqual(coupon.points, 0)
        self.assertGreaterEqual(points.points, 60, "the points weren't spent")

    def test_free_product_and_choice_of_product(self):
        free = self.Program.create({
            'name': "Free gift", 'program_type': 'promotion', 'applies_on': 'current',
            'trigger': 'auto', 'rule_ids': [Command.create({})],
            'reward_ids': [Command.create({
                'reward_type': 'product', 'reward_product_id': self.case.id,
            })],
        })
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(self._listed(cart), [("Free gift", 0, True)])
        self.assertEqual(cart.amount_total, 1000)
        self.assertIn(self.case, cart.order_line.product_id)

        tag = self.env['product.tag'].create({'name': "Gift"})
        strap = self._create_product(name="Strap", list_price=20, product_tag_ids=tag.ids)
        self.case.product_tag_ids = tag
        free.reward_ids.write({'reward_product_id': False, 'reward_product_tag_id': tag.id})
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(self._listed(cart), [("Free gift", 0, False)], "the customer chooses")
        self.assertFalse(cart._choose_cart_offer(
            cart._get_cart_offer_choices()[0]['key'], product=strap,
        ))
        self.assertIn(strap, cart.order_line.product_id)
        self._visit(cart)
        self.assertIn(strap, cart.order_line.product_id)

    def test_free_shipping(self):
        self.Program.create({
            'name': "Free Shipping", 'program_type': 'promotion', 'trigger': 'auto',
            'rule_ids': [Command.create({})],
            'reward_ids': [Command.create({'reward_type': 'shipping'})],
        })
        cart = self._create_cart()
        self._visit(cart)
        delivery = self.free_delivery.copy({'fixed_price': 90})
        delivery.product_id.taxes_id = self.env['account.tax'].create({'name': "20%", 'amount': 20})
        cart._set_delivery_method(delivery)
        self.assertEqual(cart.amount_total, 1000)
        self.code_10.show_in_cart = True
        self._visit(cart)
        self.assertEqual(
            self._listed(cart), [("Free Shipping", 108, True), ("Brand 10%", 100, False)],
            "compared tax included",
        )
        self.assertFalse(self._pick(cart, self.code_10))
        self.assertEqual(cart.amount_total, 1008)

    def test_delivery_free_from_an_amount_follows_the_offer(self):
        self.code_10.show_in_cart = True
        delivery = self.free_delivery.copy({'fixed_price': 50, 'free_over': True, 'amount': 950})
        delivery.product_id.taxes_id = False
        cart = self._create_cart()
        cart._set_delivery_method(delivery)
        self.assertEqual(cart.amount_total, 1000, "free delivery from 950")
        self._visit(cart)
        self.assertEqual(cart.amount_total, 950, "900 is below 950: delivery isn't free")
        cart._choose_cart_offer('')
        self.assertEqual(cart.amount_total, 1000)
        self.assertFalse(self._pick(cart, self.code_10))
        self.assertEqual(cart.amount_total, 950)

    # === Both === #

    def test_gift_card_pays_what_remains_after_the_discount(self):
        self.code_10.show_in_cart = True
        self._create_gift_card(950)
        cart = self._create_cart()
        self._visit(cart)
        self.assertEqual(cart.amount_total, 0)
        self.assertEqual(cart._get_cart_gift_card_choices()[0]['amount'], 900)
        self.assertEqual(self._listed(cart), [("Brand 10%", 100, True)])
        cart._choose_cart_offer('')
        self.assertEqual(cart._get_cart_gift_card_choices()[0]['amount'], 950)
        self.assertEqual(cart.amount_total, 50)
        self.assertFalse(self._pick(cart, self.code_10))
        self.assertEqual(cart._get_cart_gift_card_choices()[0]['amount'], 900)

    def test_removing_rewards_from_the_cart_lines(self):
        self.code_10.show_in_cart = True
        self._create_gift_card(100)
        cart = self._create_cart()
        self._visit(cart)
        cart._cart_update_line_quantity(cart._get_cart_gift_card_lines().id, 0)
        self.assertEqual(cart.amount_total, 900)
        cart._cart_update_line_quantity(cart._get_cart_offer_lines().id, 0)
        self._visit(cart)
        self.assertEqual(cart.amount_total, 1000)

    def test_showing_the_summary_does_not_write(self):
        self.code_10.show_in_cart = True
        self._create_gift_card(100)
        cart = self._create_cart()
        self.env.flush_all()
        self.env.invalidate_all()
        self.env.cr.execute("SET TRANSACTION READ ONLY")
        self.assertEqual(self._listed(cart), [("Brand 10%", 100, False)])
        self.assertEqual(len(cart._get_cart_gift_card_choices()), 1)
        self.env.flush_all()

    def test_routes_and_template(self):
        (self.code_10 | self.code_5).show_in_cart = True
        card = self._create_gift_card(100)
        cart = self._create_cart()
        with MockRequest(self.env, website=self.website, sale_order_id=cart.id) as request:
            request.cart = cart
            self._visit(cart)
            controller = WebsiteSaleLoyaltyCartChoice()
            values = controller.choose_cart_gift_card(card.id, False)
            self.assertEqual(values['amount'], 900)
            values = controller.choose_cart_offer(next(
                c['key'] for c in cart._get_cart_offer_choices() if c['name'] == "Newsletter 5%"
            ))
            self.assertEqual(values['amount'], 950)
            summary = html.fromstring(str(values['website_sale.shorter_cart_summary']))
        self.assertTrue(summary.xpath('//input[@name="promo"]'), "the promo code box stays")
        self.assertFalse(summary.xpath('//input[@name="gift_card"]/@checked'))
        [checked] = summary.xpath('//label[input[@name="offer"][@checked]]')
        self.assertIn("Newsletter 5%", checked.text_content())
        self.assertEqual(len(summary.xpath('//input[@name="offer"]')), 3)
        self.assertFalse(summary.xpath('//form[@name="claim_reward"]'))
