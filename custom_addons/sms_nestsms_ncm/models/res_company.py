# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models

# Each text the customer can get about their NCM parcel: its template field, and the template
# this module ships for it.
TEMPLATES = {
    'out_for_delivery': ('sms_ncm_out_for_delivery_template_id', 'sms_nestsms_ncm.sms_template_ncm_out_for_delivery'),
    'failed_attempt': ('sms_ncm_failed_attempt_template_id', 'sms_nestsms_ncm.sms_template_ncm_delivery_failed'),
    'delivered': ('sms_ncm_delivered_template_id', 'sms_nestsms_ncm.sms_template_ncm_delivered'),
}


def _template_field(string, text):
    return fields.Many2one(
        'sms.template', string=string,
        domain="[('model', '=', 'stock.picking')]",
        default=lambda self: self.env.ref(TEMPLATES[text][1], raise_if_not_found=False),
    )


class ResCompany(models.Model):
    _inherit = 'res.company'

    sms_ncm_out_for_delivery_template_id = _template_field("NCM Out for Delivery SMS Template", 'out_for_delivery')
    sms_ncm_failed_attempt_template_id = _template_field("NCM Attempt Failed SMS Template", 'failed_attempt')
    sms_ncm_delivered_template_id = _template_field("NCM Delivered SMS Template", 'delivered')

    def _sms_ncm_template(self, text):
        """The template this company texts customers for `text`, a key of TEMPLATES."""
        self.ensure_one()
        field, xmlid = TEMPLATES[text]
        return self.sudo()[field] or xmlid
