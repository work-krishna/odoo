from odoo import fields
from odoo.http import request, route

from odoo.addons.payment import utils as payment_utils
from odoo.addons.website_sale_loyalty.controllers.cart import Cart


class WebsiteSaleLoyaltyCartChoice(Cart):

    @route(
        '/shop/cart/choose_gift_card',
        type='jsonrpc', auth='public', methods=['POST'], website=True, sitemap=False,
    )
    def choose_cart_gift_card(self, card_id, use):
        """Use, or stop using, one of the gift cards listed in the order summary."""
        if order_sudo := request.cart:
            order_sudo._choose_cart_gift_card(int(card_id), bool(use))
        return self._get_cart_choice_values(order_sudo)

    @route(
        '/shop/cart/choose_offer',
        type='jsonrpc', auth='public', methods=['POST'], website=True, sitemap=False,
    )
    def choose_cart_offer(self, key=None, product_id=None):
        """Pick one of the offers listed in the order summary, or none."""
        if order_sudo := request.cart:
            product_sudo = request.env['product.product'].sudo().browse(
                product_id and int(product_id)
            ).exists()
            if error := order_sudo._choose_cart_offer(key, product=product_sudo):
                request.session['error_promo_code'] = error
        return self._get_cart_choice_values(order_sudo)

    def _get_cart_choice_values(self, order_sudo):
        """The values that the cart page updates itself with, like `update_cart`'s."""
        if not order_sudo:
            return {'cart_quantity': 0}
        IrUiView = request.env['ir.ui.view']
        return {
            'cart_quantity': order_sudo.cart_quantity,
            'cart_ready': order_sudo._is_cart_ready(),
            'amount': order_sudo.amount_total,
            'minor_amount': payment_utils.to_minor_currency_units(
                order_sudo.amount_total, order_sudo.currency_id,
            ),
            'website_sale.cart_lines': IrUiView._render_template('website_sale.cart_lines', {
                'website_sale_order': order_sudo,
                'date': fields.Date.today(),
                'suggested_products': order_sudo._cart_accessories(),
            }),
            'website_sale.shorter_cart_summary': IrUiView._render_template(
                'website_sale.shorter_cart_summary', {
                    'website_sale_order': order_sudo,
                    'show_shorter_cart_summary': True,
                    **self._get_express_shop_payment_values(order_sudo),
                    **request.website._get_checkout_step_values(),
                },
            ),
        }
