# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import _, api, fields, models

from odoo.addons.customer_notification.tools.fcm import FcmClient, FcmError

_logger = logging.getLogger(__name__)

PLATFORMS = [('android', "Android"), ('ios', "iOS")]


class CustomerAppDevice(models.Model):
    """A phone with the shop's Android or iOS app, signed in as a customer. The app registers
    its Firebase token after login and again whenever Firebase rotates it."""
    _name = 'customer.app.device'
    _description = "Customer App Device"
    _order = 'last_seen desc, id desc'
    _rec_name = 'device_name'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    partner_id = fields.Many2one(related='user_id.partner_id', store=True, index=True, string="Customer")
    platform = fields.Selection(PLATFORMS, required=True)
    token = fields.Char(string="Firebase Token", required=True, groups='base.group_system')
    app_version = fields.Char()
    device_name = fields.Char(string="Device")
    last_seen = fields.Datetime(default=fields.Datetime.now)
    active = fields.Boolean(default=True)

    _token_uniq = models.Constraint('UNIQUE(token)', "This app token is already registered.")

    @api.model
    def _register_device(self, user, token, platform, app_version=None, device_name=None):
        """Create or refresh the device for `token`. A token moves to the account now signed
        in on that phone, so a shared phone only notifies whoever uses the app."""
        device = self.sudo().with_context(active_test=False).search([('token', '=', token)], limit=1)
        values = {
            'user_id': user.id,
            'platform': platform,
            'app_version': app_version or False,
            'device_name': device_name or False,
            'last_seen': fields.Datetime.now(),
            'active': True,
        }
        if device:
            device.write(values)
        else:
            device = self.sudo().create(dict(values, token=token))
        return device

    @api.model
    def _unregister_device(self, user, token):
        devices = self.sudo().search([('token', '=', token), ('user_id', '=', user.id)])
        devices.active = False
        return bool(devices)


class CustomerAppNotification(models.Model):
    """The customer's in-app inbox: every app notification is kept here, so the app can list
    them even when a push was missed or the app was installed later."""
    _name = 'customer.app.notification'
    _description = "Customer App Notification"
    _order = 'id desc'
    _rec_name = 'title'

    partner_id = fields.Many2one('res.partner', string="Customer", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company')
    stage_id = fields.Many2one('customer.notification.stage', ondelete='set null')
    title = fields.Char(required=True)
    body = fields.Text(required=True)
    res_model = fields.Char(string="Document Model")
    res_id = fields.Many2oneReference(string="Document ID", model_field='res_model')
    url = fields.Char(help="Where the notification opens, as a path on the website, e.g. /my/orders/42.")
    is_read = fields.Boolean(string="Read", index=True)
    read_date = fields.Datetime()
    push_note = fields.Char(string="Push Result", readonly=True)

    def _get_fcm_client(self):
        company = (self.company_id or self.env.company).sudo()
        if not (company.customer_app_fcm_project_id and company.customer_app_fcm_credentials):
            return None
        return FcmClient(company.customer_app_fcm_project_id, company.customer_app_fcm_credentials)

    def _push(self):
        """Push this notification to every phone the customer is signed in on. Returns a short
        result; raises FcmError(retry=True) when no phone got it for a passing reason."""
        self.ensure_one()
        devices = self.env['customer.app.device'].sudo().search([('partner_id', '=', self.partner_id.id)])
        if not devices:
            note = _("Saved in the app inbox. The customer has no phone with the app signed in.")
            self.push_note = note
            return note
        client = self._get_fcm_client()
        if not client:
            note = _("Saved in the app inbox. Push notifications aren't set up (Firebase).")
            self.push_note = note
            return note
        badge = self.search_count([('partner_id', '=', self.partner_id.id), ('is_read', '=', False)])
        data = {
            'notification_id': self.id,
            'model': self.res_model,
            'res_id': self.res_id,
            'url': self.url,
            'stage': self.stage_id.code,
        }
        delivered, retry_errors, errors = 0, [], []
        for device in devices:
            try:
                client.send(device.token, self.title, self.body, data=data, badge=badge)
                delivered += 1
            except FcmError as e:
                if e.dead_token:
                    device.active = False
                elif e.retry:
                    retry_errors.append(e.message)
                else:
                    errors.append(e.message)
        if not delivered and retry_errors:
            raise FcmError(retry_errors[0], retry=True)
        if not delivered and errors:
            raise FcmError(errors[0])
        note = _("Pushed to %(count)s of %(total)s phone(s).", count=delivered, total=len(devices))
        self.push_note = note
        return note

    def _app_values(self):
        self.ensure_one()
        return {
            'id': self.id,
            'title': self.title,
            'body': self.body,
            'stage': self.stage_id.code or None,
            'model': self.res_model or None,
            'res_id': self.res_id or None,
            'url': self.url or None,
            'is_read': self.is_read,
            'date': fields.Datetime.to_string(self.create_date),
        }
