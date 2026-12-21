# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import datetime

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.sale_order_confirmation.tests.common import OrderConfirmationCommon

# Kathmandu is UTC+5:45.
MORNING = datetime(2026, 12, 21, 5, 0)    # 10:45 in Kathmandu, a Monday
EVENING = datetime(2026, 12, 21, 14, 0)   # 19:45 in Kathmandu


@tagged('post_install', '-at_install')
class TestOrderAlerts(OrderConfirmationCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website.write({
            'order_confirmation_mode': 'manual',
            'order_alert_tz': 'Asia/Kathmandu',
            'order_alert_reminder_minutes': 30,
        })
        cls.day_team = cls.env['sale.confirmation.alert'].create({
            'website_id': cls.website.id,
            'recipient_type': 'team',
            'team_id': cls.team.id,
            'notify_activity': True,
            'notify_email': True,
            'slot_ids': [Command.create({'dayofweek': 'all', 'hour_from': 9.0, 'hour_to': 18.0})],
        })
        cls.night_manager = cls.env['sale.confirmation.alert'].create({
            'website_id': cls.website.id,
            'recipient_type': 'user',
            'user_id': cls.manager.id,
            'notify_activity': True,
            'notify_email': False,
            'slot_ids': [Command.create({'dayofweek': 'all', 'hour_from': 18.0, 'hour_to': 24.0})],
        })

    def _place(self):
        order = self._order()
        self._checkout_cod(order)
        return order

    def _todos(self, order):
        return order.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref('sale_order_confirmation.mail_activity_type_confirm_order')
        )

    def _alert_emails(self, order):
        return self.env['mail.mail'].search([
            ('model', '=', 'sale.order'), ('res_id', '=', order.id),
            ('message_type', '=', 'email_outgoing'),
        ])

    def test_slot_summary(self):
        self.assertIn("09:00", self.day_team.slot_summary)
        self.assertEqual(self.day_team.display_name, self.team.display_name)

    def test_day_team_alerted_in_their_slot(self):
        with freeze_time(MORNING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()

        todos = self._todos(order)
        self.assertEqual(todos.user_id, self.salesman, "only the team on duty")
        self.assertIn(self.customer.name, todos.summary)
        self.assertIn(self.customer.phone, str(todos.note))
        emails = self._alert_emails(order)
        self.assertEqual(emails.recipient_ids, self.salesman.partner_id)
        self.assertFalse(emails.partner_ids, "never addressed to the customer")
        self.assertFalse(emails.email_to)
        self.assertEqual(order.confirmation_alerted_user_ids, self.salesman)

        # Next run: nothing new.
        with freeze_time(MORNING.replace(minute=10)):
            self.env['sale.order']._cron_order_confirmation()
        self.assertEqual(len(self._todos(order)), 1)
        self.assertEqual(len(self._alert_emails(order)), 1)

    def test_night_slot_alerts_the_manager(self):
        with freeze_time(EVENING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()
        self.assertEqual(self._todos(order).user_id, self.manager)
        self.assertFalse(self._alert_emails(order), "the manager's line has email off")

    def test_order_waiting_overnight_reaches_the_next_slot(self):
        with freeze_time(EVENING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()
        with freeze_time(datetime(2026, 12, 22, 3, 30)):  # 09:15 next morning
            self.env['sale.order']._cron_order_confirmation()
        self.assertEqual(self._todos(order).user_id, self.salesman | self.manager)

    def test_nobody_on_duty(self):
        self.night_manager.active = False
        with freeze_time(EVENING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()
        self.assertFalse(self._todos(order))
        self.assertFalse(order.confirmation_alerted_user_ids)

    def test_reminder(self):
        with freeze_time(MORNING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()
        with freeze_time(MORNING.replace(minute=35)):
            self.env['sale.order']._cron_order_confirmation()
        reminder = self.env['mail.message'].search([
            ('model', '=', 'sale.order'), ('res_id', '=', order.id),
            ('subject', 'ilike', 'still waiting'), ('message_type', '=', 'user_notification'),
        ])
        self.assertEqual(reminder.partner_ids, self.salesman.partner_id)
        self.assertEqual(len(self._todos(order)), 1, "no second to-do")
        self.assertEqual(len(self._alert_emails(order)), 2, "the reminder email")

    def test_confirmed_order_closes_the_todo(self):
        with freeze_time(MORNING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()
        self._confirm(order)
        self.assertFalse(self._todos(order))
        with freeze_time(MORNING.replace(hour=7)):
            self.env['sale.order']._cron_order_confirmation()
        self.assertFalse(self._todos(order), "confirmed orders aren't alerted again")

    def test_customer_cancel_tells_the_alerted_staff(self):
        self.website.order_self_cancel = 'placed'
        with freeze_time(MORNING):
            order = self._place()
            self.env['sale.order']._cron_order_confirmation()
        order._customer_cancel('ios', customer_reason=self.reason_changed_mind)
        self.assertFalse(self._todos(order))
        notice = self.env['mail.message'].search([
            ('model', '=', 'sale.order'), ('res_id', '=', order.id),
            ('subject', 'ilike', 'cancelled by the customer'),
        ])
        self.assertIn(self.salesman.partner_id, notice.partner_ids)
        self.assertEqual(order.cancel_reason_id, self.env.ref('sale_order_confirmation.cancel_reason_customer_ios'))
