# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import HttpCase, tagged
from odoo.tests.common import JsonRpcException

from odoo.addons.customer_notification.tests.common import CustomerNotificationCommon


@tagged('post_install', '-at_install')
class TestCustomerAppApi(HttpCase, CustomerNotificationCommon):

    def test_device_and_inbox(self):
        self.authenticate('sita', 'sita-secret-1234')
        result = self.make_jsonrpc_request('/customer_app/v1/device/register', {
            'token': 'firebase-token', 'platform': 'ios', 'app_version': '2.1', 'device_name': "Sita's iPhone",
        })
        device = self.env['customer.app.device'].browse(result['device_id'])
        self.assertEqual(device.partner_id, self.customer)
        self.assertEqual(device.platform, 'ios')
        with self.assertRaises(JsonRpcException):
            self.make_jsonrpc_request('/customer_app/v1/device/register', {'token': 'x', 'platform': 'windows'})

        self._notify(channels=('app',))
        self._send()
        inbox = self.make_jsonrpc_request('/customer_app/v1/notifications', {})
        self.assertEqual(inbox['unread'], 1)
        self.assertEqual(inbox['notifications'][0]['title'], "Hi Sita Gurung")

        marked = self.make_jsonrpc_request('/customer_app/v1/notifications/read', {'all': True})
        self.assertEqual(marked['marked'], 1)
        self.assertEqual(self.make_jsonrpc_request('/customer_app/v1/notifications', {})['unread'], 0)

        self.assertTrue(self.make_jsonrpc_request('/customer_app/v1/device/unregister', {'token': 'firebase-token'})['unregistered'])
        self.assertFalse(device.active)

    def test_token_moves_to_new_account(self):
        other = self.env['res.users'].create({
            'login': 'ram', 'password': 'ram-secret-1234', 'name': "Ram",
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        device = self.env['customer.app.device']._register_device(other, 'shared-phone', 'android')
        self.authenticate('sita', 'sita-secret-1234')
        self.make_jsonrpc_request('/customer_app/v1/device/register', {'token': 'shared-phone', 'platform': 'android'})
        self.assertEqual(device.user_id, self.user)

    def test_requires_login(self):
        with self.assertRaises(JsonRpcException):
            self.make_jsonrpc_request('/customer_app/v1/notifications', {})
