# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleMassCancelOrders(models.TransientModel):
    _inherit = 'sale.mass.cancel.orders'

    reason_id = fields.Many2one(
        'sale.order.cancel.reason', string="Reason", domain=[('kind', '=', 'staff')],
    )
    note = fields.Char()
    has_live_order = fields.Boolean(compute='_compute_has_live_order')
    notify_customer = fields.Boolean(string="Notify Customers", default=True)

    @api.depends('sale_order_ids')
    def _compute_has_live_order(self):
        for wizard in self:
            wizard.has_live_order = any(o.placed_date or o.state == 'sale' for o in wizard.sale_order_ids)

    def action_mass_cancel(self):
        orders = self.sale_order_ids.filtered(lambda o: o.state != 'cancel')
        live = orders.filtered(lambda o: o.placed_date or o.state == 'sale')
        if live and not self.reason_id:
            raise UserError(_("Choose why these orders are cancelled: customers placed them."))
        if self.reason_id and self.reason_id.requires_note and not (self.note or '').strip():
            raise UserError(_("Write a note for “%s”.", self.reason_id.name))
        if live:
            live._confirmation_cancel(self.reason_id, note=(self.note or '').strip(), notify=self.notify_customer)
        rest = orders - live  # quotations nobody placed: Odoo's plain cancel
        if not rest:
            return True
        self.sale_order_ids = rest
        return super().action_mass_cancel()
