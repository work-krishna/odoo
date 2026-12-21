# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.sale_order_confirmation.tests.common import OrderConfirmationCommon

ALL = ['app', 'email', 'sms']


@tagged('post_install', '-at_install')
class TestOrderConfirmation(OrderConfirmationCommon):

    # Holding orders ----------------------------------------------------------------------------

    def test_automatic_mode_confirms_cod_at_checkout(self):
        self.website.order_confirmation_mode = 'auto'
        order = self._order()
        self._checkout_cod(order)

        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.confirmation_state, 'confirmed')
        self.assertEqual(order.confirm_method_id, self.env.ref('sale_order_confirmation.confirm_method_automatic'))
        self.assertTrue(order.placed_date)
        self.assertFalse(order.confirmed_by_id)
        self.assertEqual(self._channels(self._logs(order, 'order_confirmed', 'queued')), ALL)
        self.assertFalse(self._logs(order, 'order_placed'))

    def test_manual_mode_holds_cod_order(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)

        self.assertEqual(order.state, 'sent')
        self.assertEqual(order.confirmation_state, 'pending')
        self.assertTrue(order.placed_date)
        self.assertEqual(order.type_name, "Order")
        self.assertEqual(order.user_id, self.salesman)
        self.assertFalse(order._has_to_be_paid())
        # Checkout and the payment email both say “placed”: the customer hears it once.
        self.assertEqual(self._channels(self._logs(order, 'order_placed', 'queued')), ALL)
        self.assertFalse(self._logs(order, 'order_confirmed'))
        # The old NestSMS confirmation text is off.
        self.assertFalse(order.sms_confirmation_sent)

    def test_manual_mode_holds_paid_online_order(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._pay(order)

        self.assertEqual(order.state, 'sent')
        self.assertEqual(order.confirmation_state, 'pending')
        self.assertTrue(order.confirmation_paid_online)
        self.assertEqual(self._channels(self._logs(order, 'order_placed')), ALL)

    def test_manual_for_unpaid_mode(self):
        self.website.order_confirmation_mode = 'manual_unpaid'
        paid = self._order()
        self._pay(paid)
        self.assertEqual(paid.state, 'sale')
        self.assertEqual(paid.confirm_method_id, self.env.ref('sale_order_confirmation.confirm_method_paid_online'))

        cod = self._order()
        self._checkout_cod(cod)
        self.assertEqual(cod.state, 'sent')
        self.assertEqual(cod.confirmation_state, 'pending')

    def test_backend_orders_are_not_held(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order(website_id=False)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        self.assertFalse(order.confirmation_state)
        # Without send_email Odoo doesn't email a backend confirmation: only the text and app.
        self.assertEqual(self._channels(self._logs(order, 'order_confirmed')), ['app', 'sms'])

    # Confirming --------------------------------------------------------------------------------

    def test_staff_confirm_after_call(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)

        self._confirm(order)

        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.confirmation_state, 'confirmed')
        self.assertEqual(order.confirm_method_id, self.method_call)
        self.assertEqual(order.confirmed_by_id, self.salesman)
        self.assertTrue(order.confirmed_date)
        logs = self._logs(order, 'order_confirmed', 'queued')
        self.assertEqual(self._channels(logs), ALL, "one message per channel, though Odoo asks twice for the email")
        self.assertTrue(any("Confirmed (Confirmed over call)" in str(body) for body in order.message_ids.mapped('body')))

    def test_confirm_without_telling_the_customer(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        self._confirm(order, notify=False)

        self.assertEqual(order.state, 'sale')
        self.assertFalse(self._logs(order, 'order_confirmed', 'queued'))
        skipped = self._logs(order, 'order_confirmed', 'skipped')
        self.assertEqual(self._channels(skipped), ALL, "recorded once per channel")

    def test_confirm_method_note_required(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        with self.assertRaises(UserError):
            self._confirm(order, method=self.env.ref('sale_order_confirmation.confirm_method_other'))

    def test_confirm_twice_is_refused(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        self._confirm(order)
        with self.assertRaises(UserError):
            order._confirmation_confirm(self.method_call)

    # Cancelling --------------------------------------------------------------------------------

    def test_staff_cancel_with_reason(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        self._cancel(order, note="Last unit was damaged")

        self.assertEqual(order.state, 'cancel')
        self.assertEqual(order.confirmation_state, 'cancelled')
        self.assertEqual(order.cancel_reason_id, self.reason_out_of_stock)
        self.assertEqual(order.cancel_channel, 'staff')
        self.assertEqual(order.cancelled_by_id, self.salesman)
        self.assertEqual(order.customer_cancel_message, self.reason_out_of_stock.customer_message)
        self.assertEqual(self._channels(self._logs(order, 'order_cancelled', 'queued')), ALL)
        self.assertFalse(order.activity_ids, "the “Confirm order” to-do is done")

    def test_cancel_other_reason_needs_note(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        with self.assertRaises(UserError):
            self._cancel(order, reason=self.env.ref('sale_order_confirmation.cancel_reason_other'))
        self._cancel(order, reason=self.env.ref('sale_order_confirmation.cancel_reason_other'), note="Address is a lake")
        self.assertEqual(order.customer_cancel_message, "Address is a lake",
                         "without customer wording, the customer reads the note")

    def test_cancel_paid_order_asks_for_refund(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._pay(order)
        wizard = self.env['sale.order.cancel.wizard'].with_context(
            active_model='sale.order', active_id=order.id,
        ).create({'reason_id': self.reason_out_of_stock.id})
        self.assertIn("refund", wizard.warning.lower())
        wizard.action_cancel_order()
        refund = order.activity_ids.filtered(lambda a: a.summary == "Refund the customer")
        self.assertEqual(refund.user_id, self.salesman)

    def test_cancel_quotation_tells_nobody(self):
        """A quotation the customer never placed: nothing to tell."""
        order = self._order(website_id=False)
        self._cancel(order, user=self.manager)
        self.assertEqual(order.state, 'cancel')
        self.assertFalse(self._logs(order))

    def test_cancel_confirmed_order(self):
        self.website.order_confirmation_mode = 'auto'
        order = self._order()
        self._checkout_cod(order)
        self._cancel(order, reason=self.env.ref('sale_order_confirmation.cancel_reason_delivery_not_possible'))
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(self._channels(self._logs(order, 'order_cancelled')), ALL)

    def test_mass_cancel_with_reason(self):
        self.website.order_confirmation_mode = 'manual'
        placed = self._order()
        self._checkout_cod(placed)
        quote = self._order(website_id=False)
        wizard = self.env['sale.mass.cancel.orders'].create({
            'sale_order_ids': (placed | quote).ids,
            'reason_id': self.reason_out_of_stock.id,
        })
        wizard.action_mass_cancel()
        self.assertEqual((placed | quote).mapped('state'), ['cancel', 'cancel'])
        self.assertEqual(placed.cancel_reason_id, self.reason_out_of_stock)
        self.assertTrue(self._logs(placed, 'order_cancelled'))
        self.assertFalse(self._logs(quote))

    def test_mass_cancel_needs_reason_for_placed_orders(self):
        self.website.order_confirmation_mode = 'manual'
        placed = self._order()
        self._checkout_cod(placed)
        wizard = self.env['sale.mass.cancel.orders'].create({'sale_order_ids': placed.ids})
        with self.assertRaises(UserError):
            wizard.action_mass_cancel()

    # Customers cancelling ----------------------------------------------------------------------

    def test_customer_can_cancel_policy(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)

        self.website.order_self_cancel = 'never'
        self.assertFalse(order._customer_can_cancel())
        self.website.order_self_cancel = 'placed'
        self.assertTrue(order._customer_can_cancel())

        self._confirm(order)
        self.assertFalse(order._customer_can_cancel())
        self.website.order_self_cancel = 'packed'
        self.assertTrue(order._customer_can_cancel())

        picking = order.picking_ids
        picking.move_ids.quantity = 1
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertFalse(order._customer_can_cancel())

    def test_customer_cancels_on_website(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        self.env['sale.order']._cron_order_confirmation()  # alerts nobody: no alert lines

        order._customer_cancel('website', customer_reason=self.reason_changed_mind)

        self.assertEqual(order.state, 'cancel')
        self.assertEqual(order.cancel_channel, 'website')
        self.assertEqual(order.cancel_reason_id, self.env.ref('sale_order_confirmation.cancel_reason_customer_website'))
        self.assertEqual(order.cancel_customer_reason_id, self.reason_changed_mind)
        self.assertFalse(order.cancelled_by_id)
        self.assertIn(self.reason_changed_mind.customer_message or self.reason_changed_mind.name,
                      order.customer_cancel_message)
        # The salesperson hears the customer cancelled: no need to call.
        notice = self.env['mail.message'].search([
            ('model', '=', 'sale.order'), ('res_id', '=', order.id),
            ('partner_ids', 'in', self.salesman.partner_id.ids),
        ])
        self.assertTrue(notice)

    def test_customer_cancel_refused_after_confirmation(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        self._confirm(order)
        with self.assertRaises(UserError):
            order._customer_cancel('android', customer_reason=self.reason_changed_mind)
        with self.assertRaises(UserError):
            order._customer_cancel('website', customer_reason=self.reason_out_of_stock)

    # Calls -------------------------------------------------------------------------------------

    def _log_call(self, order, outcome='no_answer', notify=True):
        wizard = self.env['sale.order.call.wizard'].with_user(self.salesman).with_context(
            active_model='sale.order', active_id=order.id,
        ).create({'outcome': outcome})
        wizard.notify_customer = notify
        wizard.action_log_call()

    def test_missed_calls_then_auto_cancel(self):
        self.website.write({
            'order_confirmation_mode': 'manual',
            'order_unreachable_policy': 'auto',
            'order_unreachable_attempts': 2,
            'order_unreachable_days': 0,
        })
        order = self._order()
        self._checkout_cod(order)

        self._log_call(order)
        self.assertEqual(order.call_attempt_count, 1)
        self.assertEqual(order.state, 'sent')
        self._log_call(order, 'unreachable')
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(order.cancel_reason_id, self.env.ref('sale_order_confirmation.cancel_reason_unreachable'))
        self.assertEqual(order.cancel_channel, 'system')
        self.assertEqual(len(self._logs(order, 'order_call_missed', 'queued').filtered(lambda l: l.channel == 'sms')), 2)
        self.assertTrue(self._logs(order, 'order_cancelled'))

    def test_staff_decide_when_unreachable(self):
        self.website.write({'order_confirmation_mode': 'manual', 'order_unreachable_policy': 'manual'})
        order = self._order()
        self._checkout_cod(order)
        for _i in range(5):
            self._log_call(order)
        self.assertEqual(order.state, 'sent')
        self.assertEqual(
            len(self._logs(order, 'order_call_missed', 'queued').filtered(lambda l: l.channel == 'sms')), 3,
            "at most 3 “we tried to call” texts per order",
        )

    def test_unreachable_after_days(self):
        self.website.write({
            'order_confirmation_mode': 'manual',
            'order_unreachable_policy': 'auto',
            'order_unreachable_attempts': 3,
            'order_unreachable_days': 2,
            'order_unreachable_condition': 'all',
        })
        order = self._order()
        self._checkout_cod(order)
        order.placed_date = fields.Datetime.now() - timedelta(days=3)
        self.env['sale.order']._cron_order_confirmation()
        self.assertEqual(order.state, 'sent', "both limits needed: no calls logged yet")

        self.website.order_unreachable_condition = 'any'
        self.env['sale.order']._cron_order_confirmation()
        self.assertEqual(order.state, 'cancel')

    # Sending -----------------------------------------------------------------------------------

    def test_queued_messages_are_sent(self):
        self.website.order_confirmation_mode = 'manual'
        order = self._order()
        self._checkout_cod(order)
        self._send_notifications()

        logs = self._logs(order, 'order_placed')
        self.assertEqual(set(logs.mapped('state')), {'sent'}, logs.mapped('note'))
        email = self.env['mail.message'].search([
            ('model', '=', 'sale.order'), ('res_id', '=', order.id), ('message_type', '!=', 'sms'),
            ('partner_ids', 'in', self.customer.ids),
        ])
        self.assertIn("we received your order", email.subject)
        sms = self.env['sms.sms'].search([('mail_message_id', 'in', order.message_ids.ids)])
        self.assertEqual(len(sms), 1)
        self.assertIn(order.name, sms.body)
        inbox = self.env['customer.app.notification'].search([('partner_id', '=', self.customer.id)])
        self.assertEqual(inbox.title, f"Order {order.name} placed")
        self.assertIn("call you", inbox.body)

    def test_stage_switched_off(self):
        self.website.order_confirmation_mode = 'manual'
        stage = self.env.ref('sale_order_confirmation.stage_order_placed')
        rule = self.env['customer.notification.rule']._get_rule(stage, self.company)
        rule.write({'email': False, 'app': False})
        order = self._order()
        self._checkout_cod(order)
        self.assertEqual(self._channels(self._logs(order, 'order_placed')), ['sms'])

    def test_legacy_switches_handed_over(self):
        self.assertFalse(self.company.sms_notify_order_confirmed)
        self.assertFalse(self.company.sms_notify_payment_received)
        self.assertFalse(self.company.stock_move_email_validation)
        self.assertFalse(self.company.stock_text_confirmation)
        new_company = self.env['res.company'].create({'name': "Another Shop"})
        self.assertFalse(new_company.sms_notify_order_confirmed)
        self.assertFalse(new_company.sms_notify_payment_received)

    def test_packed_stage(self):
        self.website.order_confirmation_mode = 'auto'
        order = self._order()
        self._checkout_cod(order)
        picking = order.picking_ids
        picking.move_ids.quantity = 1
        picking.move_ids.picked = True
        picking.button_validate()
        logs = self._logs(picking, 'order_packed')
        self.assertEqual(self._channels(logs), ['app', 'sms'])
        self.assertEqual(logs.partner_id, self.customer)
        self._send_notifications()
        inbox = self.env['customer.app.notification'].search([('stage_id.code', '=', 'order_packed')])
        self.assertEqual(inbox.res_model, 'sale.order', "the app opens the order")
        self.assertEqual(inbox.res_id, order.id)
