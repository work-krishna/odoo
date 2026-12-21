# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

import requests

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.customer_notification.tests.common import CustomerNotificationCommon, json_response


@tagged('post_install', '-at_install')
class TestCustomerNotification(CustomerNotificationCommon):

    def test_rule_seeded_from_stage_defaults(self):
        rule = self.env['customer.notification.rule']._get_rule(self.stage, self.company)
        self.assertEqual((rule.email, rule.sms, rule.app), (True, True, True))
        self.assertEqual(rule.sms_template_id, self.sms_template)
        self.env['customer.notification.rule']._ensure_rules(self.company)
        self.assertEqual(self.env['customer.notification.rule'].search_count(
            [('stage_id', '=', self.stage.id), ('company_id', '=', self.company.id)]), 1)

    def test_queue_then_send(self):
        logs = self._notify()
        self.assertEqual(sorted(logs.mapped('channel')), ['app', 'email', 'sms'])
        self.assertEqual(set(logs.mapped('state')), {'queued'})

        self._send()
        self.assertEqual(set(logs.mapped('state')), {'sent'}, logs.mapped('note'))
        email = self.customer.message_ids.filtered(lambda m: m.subject == "Welcome Sita Gurung")
        self.assertEqual(email.partner_ids, self.customer)
        sms = self.env['sms.sms'].search([('mail_message_id', 'in', self.customer.message_ids.ids)])
        self.assertEqual(sms.body, "Flagship-Store: Hello Sita Gurung")
        inbox = self.env['customer.app.notification'].search([('partner_id', '=', self.customer.id)])
        self.assertEqual(inbox.title, "Hi Sita Gurung")
        self.assertIn("no phone with the app", inbox.push_note)

    def test_repeats_are_dropped(self):
        self._notify()
        self._notify()
        self._notify()
        logs = self.env['customer.notification.log'].search([('stage_id', '=', self.stage.id)])
        self.assertEqual(len(logs), 6, "max_per_record = 2 for each of the 3 channels")

    def test_not_notified_is_recorded_once(self):
        self.stage.max_per_record = 1
        self._notify(notify=False)
        self._notify(notify=False, channels=('email',))
        logs = self.env['customer.notification.log'].search([('stage_id', '=', self.stage.id)])
        self.assertEqual(sorted(logs.mapped('channel')), ['app', 'email', 'sms'])
        self.assertEqual(set(logs.mapped('state')), {'skipped'})
        # Skipped rows don't use up the stage: a real message can still go.
        self.assertEqual(len(self._notify().filtered(lambda l: l.state == 'queued')), 3)

    def test_channel_switched_off(self):
        rule = self.env['customer.notification.rule']._get_rule(self.stage, self.company)
        rule.write({'sms': False, 'app': False})
        self.assertEqual(self._notify().mapped('channel'), ['email'])
        rule.email = False
        self.assertFalse(self._notify())

    def test_inactive_stage(self):
        self.stage.active = False
        self.assertFalse(self._notify())

    def test_rule_needs_texts(self):
        rule = self.env['customer.notification.rule']._get_rule(self.stage, self.company)
        self.stage.default_sms_template_id = False
        with self.assertRaises(ValidationError):
            rule.write({'sms_template_id': False, 'sms': True})
        with self.assertRaises(ValidationError):
            self.stage.default_app_title = False
            rule.write({'app_title': False, 'app': True})

    def test_skipped_without_email_or_number(self):
        self.customer.write({'email': False, 'phone': False})
        logs = self._notify(channels=('email', 'sms'))
        self._send()
        self.assertEqual(set(logs.mapped('state')), {'skipped'})

    def test_reset_to_default(self):
        rule = self.env['customer.notification.rule']._get_rule(self.stage, self.company)
        rule.write({'email': False, 'app_title': "Changed"})
        rule.action_reset_to_default()
        self.assertTrue(rule.email)
        self.assertEqual(rule.app_title, self.stage.default_app_title)

    def test_send_again(self):
        logs = self._notify(channels=('sms',))
        self._send()
        logs.action_send_again()
        self.assertTrue(self.env['customer.notification.log'].search([
            ('stage_id', '=', self.stage.id), ('state', '=', 'queued'),
        ]))

    # App push ----------------------------------------------------------------------------------

    def _device(self, token='token-1', platform='android'):
        return self.env['customer.app.device']._register_device(self.user, token, platform, app_version='1.0')

    def test_push_to_every_phone(self):
        self._enable_push()
        self._device('token-android')
        self._device('token-iphone', 'ios')
        logs = self._notify(channels=('app',))
        self._send()
        self.assertEqual(logs.state, 'sent')
        self.assertEqual(len(self.google.sent), 2)
        self.assertEqual(self.google.token_requests, 1, "one access token for both")
        message = self.google.sent[0]
        self.assertEqual(message['notification'], {'title': "Hi Sita Gurung", 'body': "Welcome to the shop."})
        self.assertEqual(message['data']['stage'], 'test_welcome')
        self.assertEqual(message['apns']['payload']['aps']['badge'], 1)
        self.assertIn("2 of 2", logs.note)

    def test_dead_token_is_dropped(self):
        self._enable_push()
        dead = self._device('token-old')
        self._device('token-new')
        self.google.dead_tokens = {'token-old'}
        logs = self._notify(channels=('app',))
        self._send()
        self.assertEqual(logs.state, 'sent')
        self.assertFalse(dead.active)
        self.assertIn("1 of 2", logs.note)

    def test_push_retried_later(self):
        self._enable_push()
        self._device()
        self.google.send_replies = [json_response(503, {'error': {'status': 'UNAVAILABLE', 'message': "Busy"}})]
        logs = self._notify(channels=('app',))
        self._send()
        self.assertEqual(logs.state, 'queued')
        self.assertEqual(logs.attempts, 1)
        self.assertGreater(logs.next_try, fields.Datetime.now())

        self._send()
        self.assertEqual(len(self.google.sent), 1, "not before next_try")
        logs.next_try = fields.Datetime.now() - timedelta(minutes=1)
        self._send()
        self.assertEqual(logs.state, 'sent')
        self.assertEqual(len(self.env['customer.app.notification'].search([('partner_id', '=', self.customer.id)])), 1,
                         "one inbox entry, pushed again")

    def test_push_unreachable_gives_up(self):
        self._enable_push()
        self._device()
        self.google.send_replies = [requests.ConnectionError("down")] * 3
        logs = self._notify(channels=('app',))
        for _attempt in range(3):
            logs.next_try = False
            self._send()
        self.assertEqual(logs.state, 'failed')
        self.assertIn("app inbox", logs.note)

    def test_check_settings_button(self):
        self._enable_push()
        settings = self.env['res.config.settings'].create({})
        action = settings.action_check_customer_app_push()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(self.google.token_requests, 1)
