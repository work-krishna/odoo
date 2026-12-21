# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models

from odoo.addons.sale_order_confirmation.const import CALL_OUTCOMES


class SaleOrderCallAttempt(models.Model):
    """A call to the customer that didn't reach them."""
    _name = 'sale.order.call.attempt'
    _description = "Order Confirmation Call"
    _order = 'date desc, id desc'

    order_id = fields.Many2one('sale.order', required=True, index=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Called By", default=lambda self: self.env.user)
    date = fields.Datetime(required=True, default=fields.Datetime.now)
    outcome = fields.Selection(CALL_OUTCOMES, required=True, default='no_answer')
    note = fields.Char()
