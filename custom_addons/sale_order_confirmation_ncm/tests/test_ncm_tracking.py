# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.delivery_ncm.tests.common import NcmCommon
from odoo.addons.sms_nestsms.tests.common import patch_nestsms

NCM_STAGES = (
    'ncm_picked_up', 'ncm_in_transit', 'ncm_arrived', 'ncm_ready_to_collect',
    'ncm_out_for_delivery', 'ncm_failed_attempt', 'ncm_delivered',
)


@tagged('post_install', '-at_install')
class TestNcmTracking(NcmCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({'sms_nestsms_api_key': 'nsms_live_test', 'sms_brand_name': 'Flagship-Store'})
        cls.customer.email = 'sita@example.com'
        # Every NCM stage on every channel, whatever the install carried over.
        Rule = cls.env['customer.notification.rule']
        for code in NCM_STAGES:
            stage = cls.env['customer.notification.stage']._get_by_code(code)
            Rule._get_rule(stage, cls.env.company).write({'email': True, 'sms': True, 'app': True})

    def setUp(self):
        super().setUp()
        self.nestsms = patch_nestsms(self)

    def _sent_parcel(self, carrier=None):
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': self.phone_product.id, 'price_unit': 25000.0})],
        })
        order.set_delivery_line(carrier or self.ncm, 150.0)
        order.action_confirm()
        picking = order.picking_ids
        self._route_created_order()
        self._validate(picking)
        self.assertTrue(picking.ncm_order_id)
        return order, picking

    def _codes(self, picking):
        logs = self.env['customer.notification.log'].search([
            ('res_model', '=', 'stock.picking'), ('res_id', '=', picking.id),
        ], order='id')
        codes = []
        for code in logs.mapped('stage_id.code'):
            if code not in codes:
                codes.append(code)
        return codes

    def _steps(self, order):
        parcel = order._customer_tracking()['parcels'][0]
        return [(step['key'], step['done']) for step in parcel['steps']], parcel

    def test_old_switches_handed_over(self):
        self.assertFalse(self.ncm.ncm_notify_customer)
        self.assertFalse(self.ncm.ncm_notify_customer_sms)
        order, picking = self._sent_parcel()
        picking._ncm_set_current_status('Sent for Delivery')
        # No text or email from the old code: the stage's messages wait in the queue.
        self.assertFalse(self.env['sms.sms'].search([('mail_message_id', 'in', picking.message_ids.ids)]))
        self.assertEqual(self._codes(picking), ['order_packed', 'ncm_out_for_delivery'])

    def test_door_delivery_steps_and_stages(self):
        order, picking = self._sent_parcel()
        steps, parcel = self._steps(order)
        self.assertEqual(steps, [
            ('placed', True), ('confirmed', True), ('packed', True),
            ('ncm_picked_up', False), ('ncm_in_transit', False), ('ncm_arrived', False),
            ('ncm_out_for_delivery', False), ('ncm_delivered', False),
        ])
        self.assertEqual(parcel['steps'][4]['label'], "On the way to Pokhara")

        for status in ('Pickup Complete', 'Dispatched', 'Arrived', 'Sent for Delivery'):
            picking._ncm_set_current_status(status)
            self.env['ncm.order.status'].create({
                'picking_id': picking.id, 'ncm_order_id': picking.ncm_order_id,
                'status': status, 'ncm_state': picking.ncm_state,
            })
        steps, parcel = self._steps(order)
        self.assertEqual([done for _key, done in steps], [True] * 7 + [False])
        self.assertTrue(parcel['steps'][6]['current'])
        self.assertIn("To pay on delivery", parcel['steps'][6]['detail'])
        self.assertEqual(order._customer_tracking()['status'], "Out for delivery")

        picking._ncm_set_current_status('Delivered')
        self.assertEqual(order._customer_tracking()['state'], 'done')
        self.assertEqual(self._codes(picking), [
            'order_packed', 'ncm_picked_up', 'ncm_in_transit', 'ncm_arrived', 'ncm_out_for_delivery', 'ncm_delivered',
        ])

        # Each stage reached the customer on every channel, once.
        self.env['customer.notification.log']._cron_send_queued()
        sms = self.env['sms.sms'].search([('mail_message_id', 'in', picking.message_ids.ids)], order='id')
        self.assertEqual(len(sms), 6)
        self.assertIn("picked up by Nepal Can Move", sms[1].body)
        self.assertIn("on its way to the Nepal Can Move Pokhara branch", sms[2].body)
        inbox = self.env['customer.app.notification'].search([('partner_id', '=', self.customer.id)])
        self.assertIn(f"Order {order.name} delivered", inbox.mapped('title'))
        emails = self.env['mail.mail'].search([('model', '=', 'stock.picking'), ('res_id', '=', picking.id)])
        self.assertTrue(emails)
        self.assertEqual(set(emails.recipient_ids.ids), {self.customer.id})

    def test_repeated_status_tells_once(self):
        order, picking = self._sent_parcel()
        picking._ncm_set_current_status('Sent for Delivery')
        picking._ncm_set_current_status('Sent for Delivery')
        logs = self.env['customer.notification.log'].search([
            ('res_model', '=', 'stock.picking'), ('res_id', '=', picking.id),
            ('stage_id.code', '=', 'ncm_out_for_delivery'), ('channel', '=', 'sms'),
        ])
        self.assertEqual(len(logs), 1)

    def test_failed_attempt(self):
        order, picking = self._sent_parcel()
        picking._ncm_set_current_status('Arrived')
        picking._ncm_set_current_status('Sent for Delivery')
        picking._ncm_set_current_status('Arrived')  # back at the branch: the attempt failed
        self.assertEqual(self._codes(picking), ['order_packed', 'ncm_arrived', 'ncm_out_for_delivery', 'ncm_failed_attempt'])
        self.env['ncm.order.status'].create([
            {'picking_id': picking.id, 'ncm_order_id': picking.ncm_order_id, 'status': status, 'ncm_state': state}
            for status, state in (('Arrived', 'in_transit'), ('Sent for Delivery', 'out_for_delivery'), ('Arrived', 'in_transit'))
        ])
        tracking = order._customer_tracking()
        self.assertIn("couldn't deliver", tracking['parcels'][0]['notice'])
        self.assertEqual(tracking['status'], "Arrived at the Pokhara branch")

    def test_returning(self):
        order, picking = self._sent_parcel()
        picking._ncm_set_current_status('Order Marked Return')
        self.assertNotIn('ncm_returning', self._codes(picking), "off by default")
        tracking = order._customer_tracking()
        self.assertIn("way back to us", tracking['parcels'][0]['notice'])
        self.assertEqual((tracking['state'], tracking['status']), ('returning', "Returning to us"))
        picking._ncm_set_current_status('Returned to Vendor')
        tracking = order._customer_tracking()
        self.assertEqual((tracking['state'], tracking['status']), ('returned', "Returned to us"))

    def test_collect_at_branch(self):
        collect = self.env.ref('delivery_ncm.delivery_carrier_ncm_branch')
        collect.write({
            'ncm_api_token': 'test-token',
            'ncm_from_branch_id': self.branch_tinkune.id,
            'prod_environment': False,
        })
        order, picking = self._sent_parcel(collect)
        keys = [key for key, _done in self._steps(order)[0]]
        self.assertNotIn('ncm_out_for_delivery', keys)
        picking._ncm_set_current_status('Arrived')
        self.assertEqual(self._codes(picking), ['order_packed', 'ncm_ready_to_collect'])
        parcel = order._customer_tracking()['parcels'][0]
        arrived = next(step for step in parcel['steps'] if step['key'] == 'ncm_arrived')
        self.assertTrue(arrived['label'].startswith("Ready to collect at the"))
        self.assertTrue(arrived['done'])

    def test_preview_before_packing(self):
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': self.phone_product.id, 'price_unit': 25000.0})],
        })
        order.set_delivery_line(self.ncm, 150.0)
        order.action_quotation_sent()
        steps = [step['key'] for step in order._customer_tracking_parcels()[0]['steps']]
        self.assertEqual(steps[-1], 'ncm_delivered')
