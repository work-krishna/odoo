# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class SaleOrderConfirmMethod(models.Model):
    """How an order was confirmed: over a call, by message, automatically..."""
    _name = 'sale.order.confirm.method'
    _description = "Order Confirmation Method"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    requires_note = fields.Boolean(help="Staff must write a note when they pick this.")
    is_automatic = fields.Boolean(
        string="Set Automatically", readonly=True,
        help="Recorded by the system (paid online, automatic confirmation); staff can't pick it.",
    )


class SaleOrderCancelReason(models.Model):
    """Why an order was cancelled, with the words the customer is told."""
    _name = 'sale.order.cancel.reason'
    _description = "Order Cancellation Reason"
    _order = 'kind, sequence, id'

    name = fields.Char(required=True, translate=True, help="What staff see.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection([
        ('staff', "Picked by staff"),
        ('customer', "Picked by customers cancelling online"),
        ('channel', "Set automatically"),
    ], required=True, default='staff',
        help="Staff reasons show when staff cancel. Customer reasons are the choices customers get when they "
             "cancel on the website or in the app. Automatic ones record where a customer cancelled.",
    )
    customer_message = fields.Char(
        string="Customer Is Told", translate=True,
        help="What the customer reads in the cancellation email, SMS and app notification. "
             "Leave empty to use the note staff write.",
    )
    requires_note = fields.Boolean(help="A note is required when this reason is picked.")
