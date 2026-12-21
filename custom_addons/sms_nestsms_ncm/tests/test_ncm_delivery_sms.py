# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.fields import Command
from odoo.tests import Form, tagged

from odoo.addons.delivery_ncm.tests.common import NcmCommon
from odoo.addons.sms_nestsms.tests.common import patch_nestsms
from odoo.addons.sms_nestsms.tools.sms_api import is_gsm7


@tagged('post_install', '-at_install')
class TestNcmDeliverySms(NcmCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({'sms_nestsms_api_key': 'nsms_live_test', 'sms_brand_name': 'Flagship-Store'})
        cls.ncm.ncm_notify_customer_sms = True

    def setUp(self):
        super().setUp()
        self.nestsms = patch_nestsms(self)
        self.order = self._confirmed_order()
        self.picking = self.order.picking_ids
        self._route_created_order()
        self._validate(self.picking.with_context(skip_sms=True))
        self.assertTrue(self.picking.ncm_order_id)

    def _sms(self):
        return self.env['sms.sms'].search([('mail_message_id', 'in', self.picking.message_ids.ids)], order='id')

    def test_out_for_delivery_then_delivered(self):
        self.picking._ncm_set_current_status('Sent for Delivery')
        sms = self._sms()
        self.assertEqual(len(sms), 1)
        self.assertEqual(sms.number, '+9779841234567')
        self.assertTrue(self.picking.ncm_cod_amount, "Unpaid order: NCM collects cash.")
        self.assertEqual(sms.body, (
            f"Flagship-Store: Your order {self.order.name} is out for delivery with Nepal Can Move today. "
            f"Please keep Rs. {self.picking.ncm_cod_amount:.2f} ready."
        ))

        self.picking._ncm_set_current_status('Delivered')
        sms = self._sms()
        self.assertEqual(len(sms), 2)
        self.assertEqual(sms[1].body, f"Flagship-Store: Your order {self.order.name} has been delivered. Thank you for shopping with us!")

        self.assertTrue(all(is_gsm7(body) for body in sms.mapped('body')))
        sms.send(unlink_sent=False)  # only the parcel's texts: the order confirmation is queued too
        self.assertEqual([call['payload']['to'] for call in self.nestsms.calls], ['9841234567', '9841234567'])
        self.assertEqual(set(sms.mapped('state')), {'pending'})

    def test_prepaid_parcel_no_cash_line(self):
        self.picking.ncm_cod_amount = 0.0
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.assertNotIn('Rs.', self._sms().body)

    def test_once_per_stage(self):
        """A second run out for delivery, or NCM repeating a status, doesn't text again."""
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.picking._ncm_set_current_status('Arrived')
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.picking._ncm_set_current_status('Sent for Delivery')
        bodies = self._sms().mapped('body')
        self.assertEqual(len(bodies), 2, "Out for delivery once, then the failed attempt.")
        self.assertIn("is out for delivery", bodies[0])
        self.assertIn("could not deliver", bodies[1])
        self.assertEqual(self.picking.ncm_sms_sent_states, 'out_for_delivery')

    def test_failed_attempt(self):
        """NCM has no "failed" status: the parcel goes out, then comes back to the branch."""
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.picking._ncm_set_current_status('Arrived')
        sms = self._sms()
        self.assertEqual(len(sms), 2)
        self.assertEqual(sms[1].body, (
            f"Flagship-Store: We could not deliver your order {self.order.name} today. "
            "Please keep your phone reachable; we will contact you to arrange delivery."
        ))
        self.assertTrue(is_gsm7(sms[1].body))
        self.assertLessEqual(len(sms[1].body), 160, "One SMS credit.")

        # Each new failed attempt texts again (a hold or a return counts), up to 3 per parcel.
        for status in ('Hold at branch', 'Return in process', 'Arrived'):
            self.picking._ncm_set_current_status('Sent for Delivery')
            self.picking._ncm_set_current_status(status)
            self.picking._ncm_set_current_status(status)  # NCM repeating itself
        self.assertEqual(len(self._sms()), 4, "Out for delivery + 3 failed attempts, the 4th not texted.")
        self.assertEqual(self.picking.ncm_sms_failed_count, 3)

    def test_no_failed_attempt_before_going_out(self):
        self.picking._ncm_set_current_status('Arrived')
        self.picking._ncm_set_current_status('Hold at branch')
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.picking._ncm_set_current_status('Delivered')
        self.assertEqual(len(self._sms()), 2, "Out for delivery and delivered only.")
        self.assertFalse(self.picking.ncm_sms_failed_count)

    def test_return_to_us_not_texted_as_delivered(self):
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.picking._ncm_set_current_status('Order Marked Return', vendor_return=True)
        # NCM shows a parcel delivered back to us as "Delivered", with vendor_return set.
        self.picking._ncm_set_current_status('Delivered', vendor_return=True)
        self.assertEqual(self.picking.ncm_state, 'returned')
        self.assertEqual(len(self._sms()), 2, "Out for delivery and the failed attempt only.")
        self.assertNotIn('has been delivered', ' '.join(self._sms().mapped('body')))

    def test_other_stages_silent(self):
        self.picking._ncm_set_current_status('Pickup Complete')
        self.picking._ncm_set_current_status('In Transit')
        self.assertFalse(self._sms())

    def test_carrier_setting_off(self):
        self.ncm.ncm_notify_customer_sms = False
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.assertFalse(self._sms())

    def test_installed_with_its_templates(self):
        company = self.env.company
        self.assertEqual(company.sms_ncm_out_for_delivery_template_id, self.env.ref('sms_nestsms_ncm.sms_template_ncm_out_for_delivery'))
        self.assertEqual(company.sms_ncm_failed_attempt_template_id, self.env.ref('sms_nestsms_ncm.sms_template_ncm_delivery_failed'))
        self.assertEqual(company.sms_ncm_delivered_template_id, self.env.ref('sms_nestsms_ncm.sms_template_ncm_delivered'))

    def test_chosen_templates(self):
        def template(body):
            return self.env['sms.template'].create({
                'name': body, 'model_id': self.env['ir.model']._get_id('stock.picking'), 'body': body,
            })
        self.env.company.write({
            'sms_ncm_out_for_delivery_template_id': template("Coming today").id,
            'sms_ncm_failed_attempt_template_id': template("Missed you").id,
            'sms_ncm_delivered_template_id': template("Delivered").id,
        })
        for status in ('Sent for Delivery', 'Arrived', 'Sent for Delivery', 'Delivered'):
            self.picking._ncm_set_current_status(status)
        self.assertEqual(self._sms().mapped('body'), ["Coming today", "Missed you", "Delivered"])

    def test_settings_choose_delivery_methods(self):
        """Settings show which NCM delivery methods text their customers, and switch them."""
        if self.env['ir.module.module']._get('sale_order_confirmation_ncm').state == 'installed':
            self.skipTest("Customer Notifications (sale_order_confirmation_ncm) hides this setting.")
        # Opened as the browser does: the tags widget asks for the methods' names too.
        values = self.env['res.config.settings'].onchange({}, [], {
            'sms_ncm_carrier_ids': {'fields': {'display_name': {}}},
        })['value']
        self.assertIn(self.ncm.id, [command[1] for command in values['sms_ncm_carrier_ids']])

        with Form(self.env['res.config.settings']) as settings:
            self.assertIn(self.ncm, list(settings.sms_ncm_carrier_ids))
            settings.sms_ncm_carrier_ids.clear()
        settings.record.execute()
        self.assertFalse(self.ncm.ncm_notify_customer_sms)
        self.picking._ncm_set_current_status('Sent for Delivery')
        self.assertFalse(self._sms())

        self.env['res.config.settings'].create({'sms_ncm_carrier_ids': [Command.set(self.ncm.ids)]}).execute()
        self.assertTrue(self.ncm.ncm_notify_customer_sms)
