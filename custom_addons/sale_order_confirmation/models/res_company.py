# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Customer Notifications sends these texts now: new companies start with the old
    # switches off, or their customers would get each text twice.
    sms_notify_order_confirmed = fields.Boolean(default=False)
    sms_notify_payment_received = fields.Boolean(default=False)
