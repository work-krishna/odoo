# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models

TEMPLATE = 'sms_nestsms_payment.sms_template_payment_received'


class ResCompany(models.Model):
    _inherit = 'res.company'

    sms_notify_payment_received = fields.Boolean(string="Text on Payment Received", default=True)
    sms_payment_received_template_id = fields.Many2one(
        'sms.template', string="Payment Received SMS Template",
        domain="[('model', '=', 'account.payment')]",
        default=lambda self: self.env.ref(TEMPLATE, raise_if_not_found=False),
        help="The text customers get when their payment is received.",
    )
