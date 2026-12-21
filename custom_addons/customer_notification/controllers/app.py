# Part of Odoo. See LICENSE file for full copyright and licensing details.
"""JSON-RPC endpoints for the shop's Android and iOS apps.

The app signs the customer in with /web/session/authenticate and keeps the session cookie;
every call below then acts as that customer. See the module README for the payloads.
"""

from odoo import fields, http
from odoo.exceptions import ValidationError
from odoo.http import request

from odoo.addons.customer_notification.models.customer_app import PLATFORMS

MAX_PAGE = 100


class CustomerAppController(http.Controller):

    @http.route('/customer_app/v1/device/register', type='jsonrpc', auth='user', methods=['POST'])
    def customer_app_register_device(self, token, platform, app_version=None, device_name=None, **kwargs):
        """Call after sign-in, and whenever Firebase gives the app a new token."""
        token = (token or '').strip()
        if not token or len(token) > 4096:
            raise ValidationError(request.env._("A Firebase token is required."))
        if platform not in dict(PLATFORMS):
            raise ValidationError(request.env._("Platform must be 'android' or 'ios'."))
        device = request.env['customer.app.device']._register_device(
            request.env.user, token, platform,
            app_version=(app_version or '')[:64] or None,
            device_name=(device_name or '')[:128] or None,
        )
        return {'device_id': device.id}

    @http.route('/customer_app/v1/device/unregister', type='jsonrpc', auth='user', methods=['POST'])
    def customer_app_unregister_device(self, token, **kwargs):
        """Call on sign-out, so the phone stops getting this customer's notifications."""
        return {'unregistered': request.env['customer.app.device']._unregister_device(request.env.user, token or '')}

    @http.route('/customer_app/v1/notifications', type='jsonrpc', auth='user', methods=['POST'], readonly=True)
    def customer_app_notifications(self, limit=30, offset=0, unread_only=False, **kwargs):
        """The customer's inbox, newest first, and how many are unread."""
        Notification = request.env['customer.app.notification'].sudo()
        domain = [('partner_id', '=', request.env.user.partner_id.id)]
        if unread_only:
            domain.append(('is_read', '=', False))
        try:
            limit = max(1, min(int(limit), MAX_PAGE))
            offset = max(0, int(offset))
        except (TypeError, ValueError):
            limit, offset = 30, 0
        notifications = Notification.search(domain, limit=limit, offset=offset)
        return {
            'notifications': [notification._app_values() for notification in notifications],
            'unread': Notification.search_count(
                [('partner_id', '=', request.env.user.partner_id.id), ('is_read', '=', False)]
            ),
        }

    @http.route('/customer_app/v1/notifications/read', type='jsonrpc', auth='user', methods=['POST'])
    def customer_app_notifications_read(self, ids=None, all=False, **kwargs):  # noqa: A002
        """Mark notifications read: the given ids, or all of them."""
        domain = [('partner_id', '=', request.env.user.partner_id.id), ('is_read', '=', False)]
        if not all:
            domain.append(('id', 'in', [int(i) for i in (ids or []) if str(i).isdigit()]))
        notifications = request.env['customer.app.notification'].sudo().search(domain)
        notifications.write({'is_read': True, 'read_date': fields.Datetime.now()})
        return {'marked': len(notifications)}
