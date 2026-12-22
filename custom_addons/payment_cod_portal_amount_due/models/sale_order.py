from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_portal_amount_due(self):
        """Return what the customer still has to pay for the order, in its currency.

        Payments reach an order two ways: online payments (transactions, `amount_paid`) and
        payments registered on its invoices, e.g. cash collected on delivery. An online payment
        is also reconciled with the invoice once there is one, so the larger of the two is what
        was paid, without counting a payment twice.

        :return: The amount due, never negative.
        :rtype: float
        """
        self.ensure_one()
        paid_on_invoices = 0.0
        for invoice in self.invoice_ids.filtered(
            lambda move: move.state == 'posted' and move.move_type == 'out_invoice'
        ):
            paid = invoice.amount_total - invoice.amount_residual
            if invoice.currency_id != self.currency_id:
                paid = invoice.currency_id._convert(
                    paid, self.currency_id, self.company_id,
                    invoice.invoice_date or fields.Date.context_today(self),
                )
            paid_on_invoices += paid
        paid = max(self.amount_paid, paid_on_invoices)
        return self.currency_id.round(max(self.amount_total - paid, 0.0))
