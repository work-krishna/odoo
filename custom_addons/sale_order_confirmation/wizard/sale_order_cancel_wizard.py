# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sale_order_confirmation.wizard.sale_order_confirm_wizard import _stage_has_channels


class SaleOrderCancelWizard(models.TransientModel):
    _name = 'sale.order.cancel.wizard'
    _description = "Cancel Order"

    order_id = fields.Many2one('sale.order', required=True, readonly=True)
    reason_id = fields.Many2one(
        'sale.order.cancel.reason', string="Reason", required=True, domain=[('kind', '=', 'staff')],
    )
    note_required = fields.Boolean(related='reason_id.requires_note')
    note = fields.Char(help="Internal note. When the reason has no customer wording, the customer reads this instead.")
    customer_message = fields.Char(string="Customer Is Told", compute='_compute_customer_message')
    notify_customer = fields.Boolean(
        string="Notify Customer", compute='_compute_notify_customer', store=True, readonly=False,
        help="Send the “Order cancelled” email, SMS and/or app notification, as set in Customer Notifications.",
    )
    warning = fields.Text(compute='_compute_warning')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if 'order_id' in fields_list and not values.get('order_id') and self.env.context.get('active_model') == 'sale.order':
            values['order_id'] = self.env.context.get('active_id')
        return values

    @api.depends('reason_id', 'note')
    def _compute_customer_message(self):
        for wizard in self:
            wizard.customer_message = wizard.reason_id.customer_message or wizard.note or False

    @api.depends('order_id')
    def _compute_notify_customer(self):
        for wizard in self:
            order = wizard.order_id
            live = bool(order.placed_date or order.state == 'sale')
            wizard.notify_customer = live and _stage_has_channels(self.env, order, 'order_cancelled')

    @api.depends('order_id')
    def _compute_warning(self):
        for wizard in self:
            order = wizard.order_id
            warnings = []
            shipped = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state == 'done')
            if shipped:
                warnings.append(_(
                    "%s already left the warehouse: cancelling the order doesn't stop it. "
                    "Ask the carrier to return it.", ', '.join(shipped.mapped('name')),
                ))
            if order.confirmation_paid_online:
                warnings.append(_("This order was paid online: a “Refund the customer” to-do is created."))
            if order.invoice_ids.filtered(lambda m: m.state == 'posted'):
                warnings.append(_("A posted invoice stays as it is: issue a credit note."))
            wizard.warning = '\n'.join(warnings) or False

    def action_cancel_order(self):
        self.ensure_one()
        note = (self.note or '').strip()
        if self.note_required and not note:
            raise UserError(_("Write a note for “%s”.", self.reason_id.name))
        if self.order_id.locked:
            raise UserError(_("You cannot cancel a locked order. Please unlock it first."))
        self.order_id._confirmation_cancel(self.reason_id, note=note, channel='staff', notify=self.notify_customer)
        return {'type': 'ir.actions.act_window_close'}
