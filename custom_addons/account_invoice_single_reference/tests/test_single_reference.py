from lxml import html

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestSingleReference(AccountTestInvoicingCommon):

    def _invoice(self, ref, origin='S00026', post=True):
        return self._create_invoice(
            ref=ref,
            invoice_origin=origin,
            payment_reference=origin,
            invoice_line_ids=[Command.create({'product_id': self.product_a.id, 'price_unit': 100.0})],
            post=post,
        )

    def _render(self, invoice):
        content, _type = self.env['ir.actions.report']._render_qweb_html(
            'account.report_invoice', invoice.ids,
        )
        return html.fromstring(content)

    def test_order_number_once(self):
        """A website order gives the invoice its number as both origin and reference."""
        doc = self._render(self._invoice(ref='S00026'))
        self.assertFalse(doc.xpath("//div[@name='origin']"), "Source repeats the reference")
        reference = doc.xpath("//div[@name='reference']")
        self.assertEqual(len(reference), 1)
        self.assertIn('S00026', reference[0].text_content())

    def test_customer_reference_kept(self):
        """A reference of the customer's own differs from the order: both are shown."""
        doc = self._render(self._invoice(ref='PO-4711'))
        self.assertIn('S00026', doc.xpath("//div[@name='origin']")[0].text_content())
        self.assertIn('PO-4711', doc.xpath("//div[@name='reference']")[0].text_content())

    def test_payment_communication_until_paid(self):
        invoice = self._invoice(ref='S00026')
        self.assertTrue(
            self._render(invoice).xpath("//p[@name='payment_communication']"),
            "An invoice to pay still says what to write on the transfer",
        )
        self._register_payment(invoice)
        self.assertEqual(invoice.payment_state, self.env['account.move']._get_invoice_in_payment_state())
        self.assertFalse(self._render(invoice).xpath("//p[@name='payment_communication']"))
