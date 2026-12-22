from odoo import models


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_cod_portal_amount_due(self, invoice=None, sale_order=None):
        """Return what is still due on the document of a portal page, for a pending Cash on
        Delivery transaction.

        :param account.move invoice: The invoice of the page, if it is an invoice page.
        :param sale.order sale_order: The order of the page, if it is an order page.
        :return: (amount, currency), or None when the transaction isn't a pending Cash on Delivery
                 one or the page shows neither document.
        :rtype: tuple | None
        """
        self.ensure_one()
        if not (
            self.provider_code == 'custom'
            and self.provider_id.custom_mode == 'cash_on_delivery'
            and self.state == 'pending'
        ):
            return None
        if invoice:
            invoice = invoice.sudo()
            amount = invoice.amount_residual if invoice.state == 'posted' else invoice.amount_total
            return amount, invoice.currency_id
        if sale_order:
            sale_order = sale_order.sudo()
            return sale_order._get_portal_amount_due(), sale_order.currency_id
        return None
