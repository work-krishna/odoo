# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.delivery_ncm.tests.common import NcmCommon, fake_response

RATINGS = '/api/v2/vendor/ratings'


@tagged('post_install', '-at_install')
class TestNcmCustomerRecord(NcmCommon):

    def _route_record(self, total=0, delivered=0, returned=0):
        """What NCM's /api/v2/vendor/ratings answers for a known phone number."""
        self.fake.routes[('GET', RATINGS)] = fake_response(200, {
            'phone': '9841234567',
            'total_orders': total,
            'total_delivered': delivered,
            'total_returned': returned,
            'last_update': '2026-12-10T10:00:00+05:45',
        })

    def _placed_order(self, partner=None):
        """An order the customer placed: website orders paid on delivery become sent quotations."""
        order = self.env['sale.order'].create({
            'partner_id': (partner or self.customer).id,
            'order_line': [Command.create({'product_id': self.phone_product.id, 'price_unit': 25000.0})],
        })
        order.set_delivery_line(self.ncm, 150.0)
        order.action_quotation_sent()
        return order

    def _run_check(self):
        self.env['sale.order']._ncm_cron_check_customer_records()

    def test_placed_order_shows_customer_record(self):
        self._route_record(total=18, delivered=10, returned=6)
        order = self._placed_order()
        trigger = self.env['ir.cron.trigger'].search([
            ('cron_id', '=', self.env.ref('delivery_ncm.ir_cron_ncm_check_customer_records').id),
        ])
        self.assertEqual(len(trigger), 1, "Placing the order should schedule the check.")
        delay = trigger.call_at - fields.Datetime.now()
        self.assertTrue(
            timedelta(seconds=50) <= delay <= timedelta(minutes=1),
            "The check waits a minute, so that the order confirmation email (async cron) goes first.",
        )

        self._run_check()

        calls = self.fake.calls_to(RATINGS, 'GET')
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]['params'], {'phone': '9841234567'}, "NCM is asked with the bare phone number.")
        self.assertEqual(calls[0]['headers']['Authorization'], 'Token test-token')
        self.assertEqual(order.ncm_record_state, 'done')
        self.assertTrue(order.ncm_record_current)
        self.assertEqual(order.ncm_record_risk, 'high', "6 returns: 38% of 16 finished orders")
        record = order.ncm_record_id
        self.assertEqual((record.total_orders, record.total_delivered, record.total_returned), (18, 10, 6))
        self.assertEqual(record.in_progress, 2)
        self.assertIn(order, self.env['sale.order'].search([('ncm_record_risk', 'in', ['some', 'high'])]))
        self.assertEqual(
            order.ncm_record_summary,
            "18 orders: 10 delivered, 6 returned (38%), 2 on the way (phone 9841234567)"
            " · NCM test environment, not real data",
        )

    def test_risk_levels(self):
        Record = self.env['ncm.customer.record']
        cases = [
            ((0, 0, 0), 'new'),
            ((2, 0, 0), 'new'),      # only parcels on the way
            ((10, 10, 0), 'good'),
            ((11, 10, 1), 'some'),   # a single return is not a pattern
            ((1, 0, 1), 'some'),
            ((12, 10, 2), 'some'),   # 2 returns, but only 17% of finished orders
            ((5, 2, 3), 'high'),
            ((3, 1, 2), 'high'),
        ]
        for (total, delivered, returned), risk in cases:
            record = Record.create({
                'phone': f'98000{total}{delivered}{returned}', 'environment': 'production',
                'total_orders': total, 'total_delivered': delivered, 'total_returned': returned,
            })
            self.assertEqual(record.risk, risk, f"{total} orders, {delivered} delivered, {returned} returned")

    def test_unknown_phone_number(self):
        self.fake.routes[('GET', RATINGS)] = fake_response(404, {'detail': "No customer found with this phone number"})
        order = self._placed_order()
        self._run_check()
        self.assertEqual(order.ncm_record_state, 'done')
        self.assertEqual(order.ncm_record_risk, 'new')
        self.assertIn("No NCM delivery history", order.ncm_record_summary)

    def test_recent_answer_is_reused_and_button_refreshes(self):
        self._route_record(total=4, delivered=4)
        first = self._placed_order()
        self._run_check()
        second = self._placed_order()
        self._run_check()
        self.assertEqual(len(self.fake.calls_to(RATINGS)), 1, "A same-day answer for the same phone is reused.")
        self.assertEqual(second.ncm_record_id, first.ncm_record_id)

        self._route_record(total=5, delivered=4, returned=1)
        second.action_ncm_check_customer_record()
        self.assertEqual(len(self.fake.calls_to(RATINGS)), 2, "The refresh button always asks NCM.")
        self.assertEqual(first.ncm_record_risk, 'some', "Both orders show the customer's latest record.")

        first.ncm_record_id.checked_date = fields.Datetime.now() - timedelta(days=1)
        third = self._placed_order()
        self._run_check()
        self.assertEqual(len(self.fake.calls_to(RATINGS)), 3, "An old answer is asked again.")
        self.assertEqual(third.ncm_record_state, 'done')

    def test_failure_does_not_block_and_is_retried(self):
        self.fake.routes[('GET', RATINGS)] = fake_response(500, text="<html><title>Server Error</title></html>")
        order = self._placed_order()
        self._run_check()
        self.assertEqual(order.ncm_record_state, 'failed')
        self.assertIn("Could not ask NCM", order.ncm_record_summary)
        self.assertEqual(order.state, 'sent', "The order itself is untouched.")

        self._run_check()
        self.assertEqual(len(self.fake.calls_to(RATINGS)), 1, "No retry within the hour.")

        self._route_record(total=1, delivered=1)
        order.ncm_record_checked_date = fields.Datetime.now() - timedelta(hours=2)
        self._run_check()
        self.assertEqual(order.ncm_record_state, 'done')
        self.assertEqual(order.ncm_record_risk, 'good')

    def test_phone_number_rules(self):
        self._route_record(total=1, delivered=1)
        no_phone = self.env['res.partner'].create({'name': 'Hari Thapa'})
        order = self._placed_order(partner=no_phone)
        self._run_check()
        self.assertEqual(order.ncm_record_state, 'no_phone')
        self.assertFalse(self.fake.calls_to(RATINGS))
        self.assertEqual(order.ncm_record_summary, "No phone number on the customer")

        order = self._placed_order()
        self._run_check()
        self.assertTrue(order.ncm_record_current)
        self.customer.phone = '9851111111'
        self.assertFalse(order.ncm_record_current)
        self.assertEqual(order.ncm_record_summary, "Phone number changed: check again")

    def test_drafts_are_not_checked_automatically(self):
        self._route_record(total=1, delivered=1)
        self.env['sale.order'].create({'partner_id': self.customer.id})
        self._run_check()
        self.assertFalse(self.fake.calls_to(RATINGS), "Carts and draft quotations are not looked up.")

    def test_confirmed_order_is_checked(self):
        self._route_record(total=2, delivered=2)
        order = self._confirmed_order()
        self._run_check()
        self.assertEqual(order.ncm_record_state, 'done')
        self.assertEqual(order.ncm_record_risk, 'good')
