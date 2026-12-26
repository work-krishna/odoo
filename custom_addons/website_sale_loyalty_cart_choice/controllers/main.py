from odoo.http import request, route

from odoo.addons.website_sale_loyalty.controllers.main import WebsiteSale


class WebsiteSaleLoyaltyCartChoiceCode(WebsiteSale):

    @route()
    def pricelist(self, promo, reward_id=None, **post):
        """Override of `website_sale_loyalty`: the offer of the code entered is picked, in place of
        the one claimed."""
        order_sudo = request.cart
        if promo and order_sudo and (offers := order_sudo._enter_cart_offer_code(promo)):
            offer = next(
                (offer for offer in offers if offer.reward.id == reward_id),
                order_sudo._get_best_cart_offer(offers),
            )
            if error := order_sudo._choose_cart_offer(offer.key):
                request.session['error_promo_code'] = error
            else:
                request.session['successful_code'] = promo
            return request.redirect(post.get('r', '/shop/cart'))

        response = super().pricelist(promo, reward_id=reward_id, **post)
        if order_sudo:
            # The customer wants to use the gift card whose code they enter, even if they had
            # unticked it
            order_sudo.cart_declined_gift_card_ids -= order_sudo.applied_coupon_ids
        return response
