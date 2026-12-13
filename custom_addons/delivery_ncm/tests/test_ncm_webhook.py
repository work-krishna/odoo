# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json

from odoo.tests import HttpCase, tagged

from odoo.addons.delivery_ncm.models.delivery_carrier import split_webhook
from odoo.addons.delivery_ncm.tests.common import NcmCommon, fake_response

# Payloads as NCM's webhook document (v1.4) gives them.
DISPATCHED = {
    'order_ids': ['747', '748'], 'status': 'Dispatched',
    'timestamp': '2026-11-21T05:51:35.006775+00:00', 'event': 'order_dispatched',
}
MARKED_RETURN = {
    'order_ids': ['747'], 'status': 'Order Marked Return',
    'timestamp': '2026-11-22T05:50:12.418302+00:00', 'event': 'order_marked_rtv',
    'returnReason': 'Customer refused the parcel',
}
RTV_DELIVERED = {
    'order_ids': ['746', '747'], 'status': 'RTV Delivered',
    'timestamp': '2026-11-23T05:52:04.093191+00:00', 'event': 'rtv_delivery',
    'orders': [{'order_id': '746', 'delivery_charge': '127.50'}, {'order_id': '747', 'delivery_charge': '85.00'}],
}
DELIVERED = {
    'order_id': '747', 'status': 'Delivered', 'cod_charge': '25150.00', 'delivery_charge': '99.00',
    'timestamp': '2026-11-21T10:00:00.000000+00:00', 'event': 'delivery_completed',
}
REFUND = {
    'order_id': '747', 'status': 'Refund Initiated',
    'customer_order': {'order_id': '800', 'cod_charge': '-1500.00', 'delivery_charge': '150.00'},
    'refund_order': {'order_id': '801', 'cod_charge': '1500.00', 'delivery_charge': '0.00'},
    'timestamp': '2026-11-24T11:47:01.123456+00:00', 'event': 'refund_initiated',
}
COMMENT = {
    'order_id': '999999', 'comment_id': '789000', 'comment': 'Customer not answering the phone',
    'comment_type': 'Info', 'display': 'External', 'status': 'None',
    'timestamp': '2026-11-24T08:12:44.512077+00:00', 'event': 'comment_added',
}
# What the portal's "Test Webhook" button sends to the Order Delivery Webhook URL.
TEST_CALL = {
    'event': 'order.status.changed', 'order_id': 'TEST-123456', 'status': 'In Transit',
    'timestamp': '2026-09-15T15:30:00.000000+05:45', 'test': True,
}


@tagged('post_install', '-at_install')
class TestNcmWebhook(NcmCommon, HttpCase):

    def setUp(self):
        super().setUp()
        self.secret = self.ncm.sudo().ncm_webhook_secret
        # What NCM really answers for an order without comments.
        self.fake.routes[('GET', '/api/v1/order/comment')] = fake_response(200, {'detail': "No comments found"})

    def _post(self, payload, secret=None):
        return self.url_open(
            f'/delivery_ncm/webhook/{secret or self.secret}',
            data=json.dumps(payload),
            headers={'Content-Type': 'application/json'},
        )

    def _shipped_picking(self):
        picking = self._confirmed_order().picking_ids
        self._route_created_order()
        self._validate(picking)
        return picking

    def _route_history(self, *rows):
        self.fake.routes[('GET', '/api/v1/order/status')] = fake_response(200, [
            {'orderid': 747, 'status': status, 'added_time': added_time, 'vendor_return': str(vendor_return)}
            for status, added_time, vendor_return in rows
        ])

    def _events(self, order_id=None):
        domain = [('ncm_order_id', '=', order_id)] if order_id is not None else []
        return self.env['ncm.webhook.event'].search(domain, order='id')

    def test_webhook_queues_then_refreshes(self):
        picking = self._shipped_picking()
        response = self._post(DELIVERED)
        self.assertEqual(response.status_code, 200)
        event = self._events(747)
        self.assertEqual(event.state, 'pending')
        self.assertEqual(picking.ncm_state, 'created', "The payload itself is not trusted.")

        self._route_history(('Delivered', '2026-11-21T15:45:00+05:45', False))
        self._route_order_detail('Delivered')
        self.env['delivery.carrier']._ncm_cron_process_webhooks()
        self.assertEqual(event.state, 'done')
        self.assertEqual(picking.ncm_state, 'delivered')

    def test_bulk_event_queues_each_order(self):
        picking = self._shipped_picking()
        self.assertEqual(self._post(DISPATCHED).status_code, 200)
        events = self._events()
        self.assertEqual(events.mapped('ncm_order_id'), [747, 748])
        self.assertEqual(set(events.mapped('state')), {'pending'})
        self.assertEqual(json.loads(events[0].payload), {
            'order_id': '747', 'status': 'Dispatched', 'event': 'order_dispatched',
            'timestamp': '2026-11-21T05:51:35.006775+00:00',
        })

        # NCM's history can lag behind the order: the order's own status is used.
        self._route_history(('Pickup Complete', '2026-11-21T09:17:25+05:45', False))
        self._route_order_detail('Dispatched')
        self.env['delivery.carrier']._ncm_cron_process_webhooks()
        self.assertEqual(events.mapped('state'), ['done', 'pending'], "748 is not ours (yet).")
        self.assertEqual((picking.ncm_status, picking.ncm_state), ('Dispatched', 'in_transit'))

        # The same call again is not processed twice.
        self._post(DISPATCHED)
        repeats = self._events() - events
        self.assertEqual(repeats.mapped('state'), ['ignored', 'ignored'])
        self.assertEqual(set(repeats.mapped('note')), {"Already received"})

    def test_return_journey(self):
        self.customer.email = 'sita@example.com'
        self.ncm.ncm_notify_customer = True
        picking = self._shipped_picking()
        picking._ncm_set_current_status('Sent for Delivery')
        Carrier = self.env['delivery.carrier']

        self._post(MARKED_RETURN)
        self._route_history(('Order Marked Return', '2026-11-22T11:35:12+05:45', True))
        self._route_order_detail('Order Marked Return', vendor_return=True)
        Carrier._ncm_cron_process_webhooks()
        self.assertEqual(picking.ncm_state, 'returning')
        note = picking.message_ids.filtered(lambda m: 'Customer refused the parcel' in (m.body or ''))
        self.assertEqual(len(note), 1, "The return reason is only in the webhook: keep it.")
        self.assertIn('Order Marked Return', note.body)

        self._post(RTV_DELIVERED)
        event = self._events(747)[-1]
        self.assertEqual(json.loads(event.payload)['delivery_charge'], '85.00', "Each order keeps its own charge.")
        # Back with us, NCM shows the order as "Delivered" again.
        self._route_history(('Delivered', '2026-11-23T11:37:04+05:45', True))
        self._route_order_detail('Delivered', vendor_return=True)
        Carrier._ncm_cron_process_webhooks()
        self.assertEqual((picking.ncm_status, picking.ncm_state), ('Delivered', 'returned'))
        self.assertFalse(picking.message_ids.filtered(lambda m: 'was delivered' in (m.subject or '')),
                         "The customer who refused the parcel is not told it was delivered.")

    def test_wrong_secret_and_test_calls(self):
        self.assertEqual(self._post({'order_id': 1}, secret='not-the-secret').status_code, 404)

        self.assertEqual(self._post(TEST_CALL).status_code, 200)
        event = self._events()
        self.assertEqual((event.state, event.note), ('ignored', 'Test call'))

        self.assertEqual(self._post({'event': 'something_new'}).status_code, 200, "Unknown events get a 2xx.")
        self.assertEqual(self._events()[-1].note, "No order number in the payload")

    def test_unknown_order_is_retried_then_dropped(self):
        self._post(COMMENT)
        event = self._events(999999)
        Carrier = self.env['delivery.carrier']
        Carrier._ncm_cron_process_webhooks()
        self.assertEqual((event.state, event.attempts), ('pending', 1))
        self.env.cr.execute(
            "UPDATE ncm_webhook_event SET create_date = now() at time zone 'UTC' - interval '3 hours' WHERE id = %s",
            [event.id],
        )
        event.invalidate_recordset()
        Carrier._ncm_cron_process_webhooks()
        self.assertEqual(event.state, 'ignored')

    def test_split_webhook(self):
        self.assertEqual([order_id for order_id, _data in split_webhook(REFUND)], [747],
                         "The refund's two new orders belong to no transfer.")
        self.assertEqual(split_webhook({'order_ids': ['5', 5, 'x'], 'order_id': '6'}), [
            (5, {'order_id': '5'}), (6, {'order_id': '6'}),
        ])
        self.assertEqual(split_webhook(TEST_CALL | {'test': False}), [])
        self.assertEqual(split_webhook(['747']), [])
