# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sms_notify_order_confirmed = fields.Boolean(related='company_id.sms_notify_order_confirmed', readonly=False)
    sms_order_confirmed_template_id = fields.Many2one(
        related='company_id.sms_order_confirmed_template_id', readonly=False)
