# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.customer_notification.tools.fcm import FcmClient, FcmError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    customer_app_fcm_project_id = fields.Char(
        related='company_id.customer_app_fcm_project_id', readonly=False,
    )
    customer_app_fcm_credentials = fields.Text(
        related='company_id.customer_app_fcm_credentials', readonly=False,
    )
    customer_app_device_count = fields.Integer(compute='_compute_customer_app_device_count')

    def _compute_customer_app_device_count(self):
        count = self.env['customer.app.device'].sudo().search_count([])
        for settings in self:
            settings.customer_app_device_count = count

    def action_open_customer_notification_rules(self):
        return self.env['customer.notification.rule'].action_open_rules()

    def action_check_customer_app_push(self):
        self.ensure_one()
        # The values on screen, saved or not.
        try:
            FcmClient(self.customer_app_fcm_project_id, self.customer_app_fcm_credentials).access_token(force=True)
        except FcmError as e:
            raise UserError(e.message) from e
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Firebase works"),
                'message': _("Google accepted the service account: the apps can receive push notifications."),
                'type': 'success',
            },
        }
