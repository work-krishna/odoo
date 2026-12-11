# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models


class AccountMoveSend(models.AbstractModel):
    _inherit = 'account.move.send'

    @api.model
    def _get_default_sending_methods(self, move) -> set:
        """Invoices queued on confirmation always go by email, whatever the contact's
        "Invoice sending" says (Manual, by Post)."""
        if (move.sending_data or {}).get('auto_email'):
            return {'email'}
        return super()._get_default_sending_methods(move)

    @api.model
    def _generate_and_send_invoices(self, moves, from_cron=False, **kwargs):
        """Don't email an invoice twice: when it was sent another way before the background
        job got to it (Odoo's automatic invoice after an online payment, or Send clicked by
        hand), drop it from the queue."""
        if from_cron:
            already_sent = moves.filtered(
                lambda move: move.is_move_sent and (move.sending_data or {}).get('auto_email')
            )
            if already_sent:
                already_sent.sending_data = False
                moves -= already_sent
            if not moves:
                return self.env['ir.attachment']
        return super()._generate_and_send_invoices(moves, from_cron=from_cron, **kwargs)
