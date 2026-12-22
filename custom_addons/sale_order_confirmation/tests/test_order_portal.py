# Part of Odoo. See LICENSE file for full copyright and licensing details.

import re

from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import JsonRpcException

from odoo.addons.sale_order_confirmation import mark_cancelled_orders
from odoo.addons.sale_order_confirmation.tests.common import OrderConfirmationCommon


@tagged('post_install', '-at_install')
class TestOrderPortal(HttpCase, OrderConfirmationCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website.write({'order_confirmation_mode': 'manual', 'order_self_cancel': 'placed'})
        cls.portal_user = cls.env['res.users'].create({
            'login': 'sita',
            'password': 'sita-secret-1234',
            'partner_id': cls.customer.id,
            'group_ids': [Command.set([cls.env.ref('base.group_portal').id])],
        })

    def _placed_order(self):
        order = self._order()
        self._checkout_cod(order)
        return order

    def _csrf(self, html):
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def test_placed_orders_are_orders(self):
        order = self._placed_order()
        quote = self._order(website_id=False)
        quote.action_quotation_sent()
        self.authenticate('sita', 'sita-secret-1234')

        orders_page = self.url_open('/my/orders').text
        self.assertIn(order.name, orders_page)
        self.assertIn("Waiting for confirmation", orders_page)
        self.assertNotIn(quote.name, orders_page)
        quotes_page = self.url_open('/my/quotes').text
        self.assertIn(quote.name, quotes_page)
        self.assertNotIn(order.name, quotes_page)

    def test_cancelled_orders_are_orders(self):
        # An order confirmed and cancelled before this module: no placed date, no confirmation state.
        old = self._order(website_id=False)
        old.action_confirm()
        old._action_cancel()
        old.write({'confirmation_state': False, 'placed_date': False})
        # A cart that checkout merged into another one, then cancelled.
        cart = self._order()
        cart.order_line.unlink()
        cart.action_cancel()
        # Cancelled with a reason, before staff confirmed it.
        placed = self._placed_order()
        self._cancel(placed)
        self.authenticate('sita', 'sita-secret-1234')

        page = self.url_open('/my/orders').text
        self.assertIn(placed.name, page)
        self.assertNotIn(old.name, page)
        self.assertNotIn(cart.name, page)

        self.env.flush_all()
        mark_cancelled_orders(self.env.cr)
        self.env.invalidate_all()
        self.assertEqual(old.confirmation_state, 'cancelled')
        self.assertEqual(cart.confirmation_state, False)
        page = self.url_open('/my/orders').text
        self.assertIn(old.name, page)
        self.assertNotIn(cart.name, page)
        listing = self.make_jsonrpc_request('/customer_app/v1/orders', {})
        self.assertEqual(sorted(o['name'] for o in listing['orders']), sorted([old.name, placed.name]))

    def test_order_page_tracker_and_cancel(self):
        order = self._placed_order()
        self.authenticate('sita', 'sita-secret-1234')
        page = self.url_open(f'/my/orders/{order.id}').text
        self.assertIn('id="order_tracking"', page)
        self.assertIn("o_order_cancel_modal", page)
        self.assertNotIn("Pay Now", page, "a pending order isn't paid from the portal")

        # No reason picked: refused.
        response = self.url_open(f'/my/orders/{order.id}/cancel', data={
            'csrf_token': self._csrf(page),
        }, allow_redirects=False)
        self.assertIn('cancel_error=reason', response.headers['Location'])
        self.assertEqual(order.state, 'sent')

        response = self.url_open(f'/my/orders/{order.id}/cancel', data={
            'csrf_token': self._csrf(page),
            'reason_id': str(self.reason_changed_mind.id),
        }, allow_redirects=False)
        self.assertNotIn('cancel_error', response.headers['Location'])
        order.invalidate_recordset()
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(order.cancel_channel, 'website')
        self.assertEqual(order.cancel_customer_reason_id, self.reason_changed_mind)

        page = self.url_open(f'/my/orders/{order.id}').text
        self.assertIn("Cancelled", page)
        self.assertNotIn("o_order_cancel_modal", page)

    def test_cancel_with_token_only(self):
        order = self._placed_order()
        page = self.url_open(order.get_portal_url()).text
        response = self.url_open(f'/my/orders/{order.id}/cancel', data={
            'csrf_token': self._csrf(page),
            'access_token': 'wrong',
            'reason_id': str(self.reason_changed_mind.id),
        }, allow_redirects=False)
        self.assertTrue(response.headers['Location'].endswith('/my'))
        self.assertEqual(order.state, 'sent')

    def test_app_order_api(self):
        order = self._placed_order()
        other = self._order(partner_id=self.env['res.partner'].create({'name': "Someone Else"}).id)
        self._checkout_cod(other)
        self.authenticate('sita', 'sita-secret-1234')

        listing = self.make_jsonrpc_request('/customer_app/v1/orders', {})
        self.assertEqual([o['name'] for o in listing['orders']], [order.name])
        self.assertEqual(listing['orders'][0]['state'], 'pending')
        self.assertTrue(listing['orders'][0]['can_cancel'])

        details = self.make_jsonrpc_request(f'/customer_app/v1/orders/{order.id}', {})
        self.assertEqual(details['parcels'][0]['steps'][0]['key'], 'placed')
        self.assertIn(self.reason_changed_mind.id, [r['id'] for r in details['cancel_reasons']])

        with self.assertRaises(JsonRpcException):
            self.make_jsonrpc_request(f'/customer_app/v1/orders/{other.id}', {})
        with self.assertRaises(JsonRpcException):
            self.make_jsonrpc_request(f'/customer_app/v1/orders/{order.id}/cancel', {
                'platform': 'android', 'reason_id': self.reason_out_of_stock.id,
            })

        result = self.make_jsonrpc_request(f'/customer_app/v1/orders/{order.id}/cancel', {
            'platform': 'android', 'reason_id': self.reason_changed_mind.id,
        })
        self.assertEqual(result['state'], 'cancelled')
        order.invalidate_recordset()
        self.assertEqual(order.cancel_reason_id, self.env.ref('sale_order_confirmation.cancel_reason_customer_android'))
        self.assertEqual(other.state, 'sent')
