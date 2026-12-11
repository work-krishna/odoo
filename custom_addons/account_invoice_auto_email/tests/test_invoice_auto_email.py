# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestInvoiceAutoEmail(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_a.email = 'partner_a@example.com'
        cls.partner_b.email = False

    def _run_send_job(self):
        with self.enter_registry_test_mode():
            self.env.ref('account.ir_cron_account_move_send').method_direct_trigger()

    def _emails(self, move):
        return self.env['mail.message'].search([
            ('model', '=', 'account.move'), ('res_id', '=', move.id),
            ('message_type', '=', 'comment'), ('partner_ids', 'in', move.partner_id.ids),
        ])

    def test_invoice_and_credit_note_emailed_once_confirmed(self):
        self.assertEqual(self.partner_a.invoice_sending_method, 'manual', "Emailed anyway: always by email.")
        invoice = self.init_invoice('out_invoice', partner=self.partner_a, amounts=[1000])
        self.assertFalse(invoice.sending_data, "Drafts are not sent.")
        invoice.action_post()
        self.assertTrue(invoice.is_being_sent)
        self.assertEqual(invoice.sending_data['author_user_id'], self.env.user.id)

        self._run_send_job()
        self.assertTrue(invoice.is_move_sent)
        self.assertFalse(invoice.is_being_sent)
        self.assertTrue(invoice.invoice_pdf_report_id, "The PDF is attached.")
        self.assertEqual(len(self._emails(invoice)), 1)

        refund = self.init_invoice('out_refund', partner=self.partner_a, amounts=[100], post=True)
        self._run_send_job()
        self.assertTrue(refund.is_move_sent)

        # Reset to draft and confirmed again: not sent a second time.
        invoice.button_draft()
        invoice.action_post()
        self.assertFalse(invoice.sending_data)

    def test_not_queued(self):
        no_email = self.init_invoice('out_invoice', partner=self.partner_b, amounts=[1000], post=True)
        bill = self.init_invoice('in_invoice', partner=self.partner_a, amounts=[1000], post=True)
        self.assertFalse(no_email.sending_data)
        self.assertFalse(bill.sending_data)

    def test_sent_another_way_first(self):
        """Odoo's automatic invoice (online payment) or a Send by hand beats the background job."""
        invoice = self.init_invoice('out_invoice', partner=self.partner_a, amounts=[1000], post=True)
        self.assertTrue(invoice.sending_data)
        self.env['account.move.send']._generate_and_send_invoices(invoice, sending_methods=['email'])
        self.assertFalse(invoice.sending_data)
        self.assertEqual(len(self._emails(invoice)), 1)

        other = self.init_invoice('out_invoice', partner=self.partner_a, amounts=[500], post=True)
        other.is_move_sent = True  # As sale's automatic invoice marks it before sending.
        self._run_send_job()
        self.assertFalse(other.sending_data)
        self.assertFalse(self._emails(other))

    def test_confirmed_by_website_sent_as_odoobot(self):
        portal = self.env['res.users'].create({
            'name': "Portal", 'login': 'auto_email_portal',
            'group_ids': [Command.set([self.env.ref('base.group_portal').id])],
        })
        invoice = self.init_invoice('out_invoice', partner=self.partner_a, amounts=[1000])
        invoice.with_user(portal).sudo().action_post()
        self.assertEqual(invoice.sending_data['author_user_id'], self.env.ref('base.user_root').id)
