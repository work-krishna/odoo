# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models

SMS_TEMPLATES = {
    'out_for_delivery': 'sms_nestsms_ncm.sms_template_ncm_out_for_delivery',
    'delivered': 'sms_nestsms_ncm.sms_template_ncm_delivered',
}
FAILED_ATTEMPT_TEMPLATE = 'sms_nestsms_ncm.sms_template_ncm_delivery_failed'
# Out for delivery, then one of these instead of "Delivered": the attempt failed. NCM shows it
# as the parcel arriving back at the branch, a hold or a return; it has no "failed" status.
FAILED_ATTEMPT_STATES = ('in_transit', 'exception', 'returning', 'returned')
MAX_FAILED_ATTEMPT_TEXTS = 3


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    ncm_sms_sent_states = fields.Char(
        copy=False, readonly=True,
        help="Technical: NCM stages the customer was already texted about, comma-separated.",
    )
    ncm_sms_failed_count = fields.Integer(
        copy=False, readonly=True,
        help="Technical: failed delivery attempts the customer was texted about.",
    )

    def _ncm_set_current_status(self, status, date=None, **kwargs):
        old_state = self.ncm_state
        res = super()._ncm_set_current_status(status, date=date, **kwargs)
        state = self.ncm_state
        if state != old_state and self.carrier_id.ncm_notify_customer_sms:
            if state in SMS_TEMPLATES:
                self._ncm_sms_customer(state)
            elif old_state == 'out_for_delivery' and state in FAILED_ATTEMPT_STATES:
                self._ncm_sms_failed_attempt()
        return res

    def _ncm_sms_customer(self, state):
        """Text the customer about `state`, at most once per parcel: a redelivery attempt
        or NCM resending a status doesn't text them again."""
        self.ensure_one()
        sent = set(filter(None, (self.ncm_sms_sent_states or '').split(',')))
        if state in sent:
            return
        customer = self.sale_id.partner_id or self._ncm_customer()
        if self._sms_nestsms_notify(SMS_TEMPLATES[state], customer):
            self.sudo().ncm_sms_sent_states = ','.join(sorted(sent | {state}))

    def _ncm_sms_failed_attempt(self):
        """Text the customer that today's delivery attempt failed: once per attempt, at most
        `MAX_FAILED_ATTEMPT_TEXTS` per parcel, so a parcel stuck in a loop can't flood them."""
        self.ensure_one()
        if self.ncm_sms_failed_count >= MAX_FAILED_ATTEMPT_TEXTS:
            return
        customer = self.sale_id.partner_id or self._ncm_customer()
        if self._sms_nestsms_notify(FAILED_ATTEMPT_TEMPLATE, customer):
            self.sudo().ncm_sms_failed_count += 1
