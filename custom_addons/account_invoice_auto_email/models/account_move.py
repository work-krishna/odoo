# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted._auto_email_queue()
        return posted

    def _auto_email_queue(self):
        """Queue confirmed customer invoices and credit notes for Odoo's background sending
        ("Send Invoices automatically"), which emails them with the PDF in the company's
        document layout. Queued rather than sent here: confirming stays fast, and a failed
        email is retried and noted on the invoice instead of blocking the confirmation."""
        to_send = self.filtered(lambda move: (
            move.move_type in ('out_invoice', 'out_refund')
            and move.state == 'posted'
            and not move.is_move_sent
            and not move.sending_data
            and move.partner_id.email
        ))
        if not to_send:
            return
        # Invoices confirmed by the website (online payment, customer actions) go out as
        # OdooBot, as Odoo's own automatic invoices do, not as the public or portal user.
        author = self.env.user if self.env.user._is_internal() else self.env.ref('base.user_root')
        to_send.sending_data = {
            'author_user_id': author.id,
            'author_partner_id': author.partner_id.id,
            'auto_email': True,
        }
        if cron := self.env.ref('account.ir_cron_account_move_send', raise_if_not_found=False):
            cron.sudo()._trigger()
