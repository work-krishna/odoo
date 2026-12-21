# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError


def _stage_has_channels(env, order, code):
    stage = env['customer.notification.stage'].sudo()._get_by_code(code)
    if not stage or not order:
        return False
    rule = env['customer.notification.rule'].sudo()._get_rule(stage, order._customer_notification_company())
    return bool(rule._enabled_channels())


class SaleOrderConfirmWizard(models.TransientModel):
    _name = 'sale.order.confirm.wizard'
    _description = "Confirm Order"

    order_id = fields.Many2one('sale.order', required=True, readonly=True)
    method_id = fields.Many2one(
        'sale.order.confirm.method', string="Confirmed How", required=True,
        domain=[('is_automatic', '=', False)],
        default=lambda self: self.env.ref('sale_order_confirmation.confirm_method_call', raise_if_not_found=False),
    )
    note_required = fields.Boolean(related='method_id.requires_note')
    note = fields.Char()
    notify_customer = fields.Boolean(
        string="Notify Customer", compute='_compute_notify_customer', store=True, readonly=False,
        help="Send the “Order confirmed” email, SMS and/or app notification, as set in Customer Notifications.",
    )
    stock_warning = fields.Text(related='order_id.confirmation_stock_warning')
    call_attempt_count = fields.Integer(related='order_id.call_attempt_count')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if 'order_id' in fields_list and not values.get('order_id') and self.env.context.get('active_model') == 'sale.order':
            values['order_id'] = self.env.context.get('active_id')
        return values

    @api.depends('order_id')
    def _compute_notify_customer(self):
        for wizard in self:
            wizard.notify_customer = _stage_has_channels(self.env, wizard.order_id, 'order_confirmed')

    def action_confirm(self):
        self.ensure_one()
        if self.note_required and not (self.note or '').strip():
            raise UserError(_("Write a note for “%s”.", self.method_id.name))
        self.order_id._confirmation_confirm(self.method_id, note=(self.note or '').strip(), notify=self.notify_customer)
        return {'type': 'ir.actions.act_window_close'}
