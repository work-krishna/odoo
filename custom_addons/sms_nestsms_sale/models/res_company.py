# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models

TEMPLATE = 'sms_nestsms_sale.sms_template_order_confirmed'


class ResCompany(models.Model):
    _inherit = 'res.company'

    sms_notify_order_confirmed = fields.Boolean(string="Text on Order Confirmation", default=True)
    sms_order_confirmed_template_id = fields.Many2one(
        'sms.template', string="Order Confirmation SMS Template",
        domain="[('model', '=', 'sale.order')]",
        default=lambda self: self.env.ref(TEMPLATE, raise_if_not_found=False),
        help="The text customers get when their order is confirmed.",
    )
