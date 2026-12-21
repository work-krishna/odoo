# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models

from odoo.addons.sale_order_confirmation.const import CALL_OUTCOMES
from odoo.addons.sale_order_confirmation.wizard.sale_order_confirm_wizard import _stage_has_channels


class SaleOrderCallWizard(models.TransientModel):
    _name = 'sale.order.call.wizard'
    _description = "Log a Missed Call"

    order_id = fields.Many2one('sale.order', required=True, readonly=True)
    phone = fields.Char(related='order_id.partner_id.phone')
    outcome = fields.Selection(CALL_OUTCOMES, required=True, default='no_answer')
    note = fields.Char()
    notify_customer = fields.Boolean(
        string="Tell the Customer We Called", compute='_compute_notify_customer', store=True, readonly=False,
        help="Send the “We tried to call you” message, as set in Customer Notifications.",
    )
    call_attempt_count = fields.Integer(related='order_id.call_attempt_count')
    auto_cancel_hint = fields.Char(compute='_compute_auto_cancel_hint')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if 'order_id' in fields_list and not values.get('order_id') and self.env.context.get('active_model') == 'sale.order':
            values['order_id'] = self.env.context.get('active_id')
        return values

    @api.depends('order_id')
    def _compute_notify_customer(self):
        for wizard in self:
            wizard.notify_customer = _stage_has_channels(self.env, wizard.order_id, 'order_call_missed')

    @api.depends('order_id')
    def _compute_auto_cancel_hint(self):
        for wizard in self:
            website = wizard.order_id.website_id
            if website.order_unreachable_policy == 'auto' and website.order_unreachable_attempts:
                left = website.order_unreachable_attempts - wizard.order_id.call_attempt_count - 1
                wizard.auto_cancel_hint = self.env._(
                    "The order is cancelled automatically after %s missed calls.", website.order_unreachable_attempts,
                ) if left > 0 else self.env._("This is the last call: logging it cancels the order automatically.")
            else:
                wizard.auto_cancel_hint = False

    def action_log_call(self):
        self.ensure_one()
        self.order_id._confirmation_log_call(self.outcome, note=(self.note or '').strip(), notify=self.notify_customer)
        return {'type': 'ir.actions.act_window_close'}
