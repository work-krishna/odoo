# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models
from odoo.fields import Command


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Mirrors each NCM delivery method's "Text Customers" box, so the switch sits with the
    # templates; it's saved to the delivery methods on Save, like any setting.
    sms_ncm_carrier_ids = fields.Many2many(
        'delivery.carrier', 'res_config_settings_sms_ncm_carrier_rel', 'config_id', 'carrier_id',
        string="Text Customers On",
        domain="[('delivery_type', '=', 'ncm'), ('company_id', 'in', [company_id, False])]",
        help="The Nepal Can Move delivery methods whose customers get these texts.",
    )
    sms_ncm_out_for_delivery_template_id = fields.Many2one(
        related='company_id.sms_ncm_out_for_delivery_template_id', readonly=False)
    sms_ncm_failed_attempt_template_id = fields.Many2one(
        related='company_id.sms_ncm_failed_attempt_template_id', readonly=False)
    sms_ncm_delivered_template_id = fields.Many2one(
        related='company_id.sms_ncm_delivered_template_id', readonly=False)

    @api.model
    def _sms_ncm_carriers(self):
        return self.env['delivery.carrier'].search([
            ('delivery_type', '=', 'ncm'), ('company_id', 'in', [self.env.company.id, False]),
        ])

    @api.model
    def get_values(self):
        res = super().get_values()
        res['sms_ncm_carrier_ids'] = [Command.set(self._sms_ncm_carriers().filtered('ncm_notify_customer_sms').ids)]
        return res

    def set_values(self):
        super().set_values()
        for carrier in self._sms_ncm_carriers():
            texting = carrier in self.sms_ncm_carrier_ids
            if carrier.ncm_notify_customer_sms != texting:
                carrier.ncm_notify_customer_sms = texting
