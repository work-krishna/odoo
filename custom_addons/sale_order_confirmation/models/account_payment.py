# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def action_post(self):
        """A customer payment confirmed: the “Payment received” stage (it replaces the NestSMS
        “Payment Received” text, whose setting moved to Customer Notifications)."""
        res = super().action_post()
        for payment in self.filtered(lambda p: p._customer_payment_received_due()):
            payment._customer_notify('payment_received')
        return res

    def _customer_payment_received_due(self):
        self.ensure_one()
        return (
            self.state in ('in_process', 'paid')
            and self.payment_type == 'inbound'
            and self.partner_type == 'customer'
            and self.partner_id
            and self.amount > 0
            # Point of Sale closing entries aren't a payment the customer just made.
            and not ('pos_session_id' in self._fields and self.pos_session_id)
        )
