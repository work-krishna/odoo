from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale


class WebsiteSaleConfirmationRedirect(WebsiteSale):

    def _prepare_shop_payment_confirmation_values(self, order):
        values = super()._prepare_shop_payment_confirmation_values(order)
        order_placed = self._is_confirmation_order_placed(order)
        values.update({
            'confirmation_order_placed': order_placed,
            'confirmation_redirect_delay': order_placed and request.website.confirmation_redirect_delay or 0,
        })
        return values

    @staticmethod
    def _is_confirmation_order_placed(order):
        """Whether the confirmation page tells the customer that their order went through.

        That is when there was nothing to pay, or the payment is pending (e.g. cash on delivery,
        wire transfer), authorized, or done for the order's amount. Otherwise the page shows a
        payment error, sometimes with buttons to pay again (Fonepay), and the customer must be
        left on it.

        :param sale.order order: the order shown on the confirmation page
        :rtype: bool
        """
        if not order.amount_total:
            return True
        tx_sudo = order.get_portal_last_transaction()
        # Same amount comparison as the page's "amount of your payment does not match" warning
        return tx_sudo.state in ('pending', 'authorized') or (
            tx_sudo.state == 'done' and order.amount_total == tx_sudo.amount
        )
