import re

from lxml import html

from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

COD_MESSAGE = 'The delivery staff will collect payment upon delivery.'
TRANSFER_MESSAGE = 'Please transfer the amount to our bank account.'


@tagged('post_install', '-at_install')
class TestCodPortalAmountDue(AccountTestInvoicingCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('sales_team.group_sale_manager')
        cls.cod = cls._create_provider('cash_on_delivery', COD_MESSAGE)
        (cls.product_a + cls.product_b).write({
            'invoice_policy': 'order',
            'taxes_id': [Command.clear()],
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner_a.id,
            'order_line': [
                Command.create({'product_id': cls.product_a.id, 'price_unit': 1000.0, 'tax_ids': []}),
                Command.create({'product_id': cls.product_b.id, 'price_unit': 99.0, 'tax_ids': []}),
            ],
        })
        cls.order.action_confirm()
        cls.tx = cls._create_pending_tx(cls.cod, cls.order)
        cls.invoice = cls.order._create_invoices()
        cls.invoice.action_post()
        cls.order._portal_ensure_token()
        cls.invoice._portal_ensure_token()

    @classmethod
    def _create_provider(cls, custom_mode, pending_msg):
        method = cls.env.ref(
            'delivery.payment_method_cash_on_delivery' if custom_mode == 'cash_on_delivery'
            else 'payment_custom.payment_method_wire_transfer'
        )
        provider = cls.env['payment.provider'].create({
            'name': custom_mode,
            'code': 'custom',
            'custom_mode': custom_mode,
            'state': 'test',
            'is_published': True,
            'company_id': cls.env.company.id,
            'payment_method_ids': [Command.set(method.ids)],
        })
        # Set after creating: core empties a new wire transfer's message.
        provider.pending_msg = f'<p>{pending_msg}</p>'
        method.active = True  # Core ships wire transfer archived; it needs a provider first.
        return provider

    @classmethod
    def _create_pending_tx(cls, provider, order):
        tx = cls.env['payment.transaction'].create({
            'provider_id': provider.id,
            'payment_method_id': provider.payment_method_ids[:1].id,
            'amount': order.amount_total,
            'currency_id': order.currency_id.id,
            'partner_id': order.partner_id.id,
            'reference': f'{order.name}-{provider.custom_mode}',
            'sale_order_ids': [Command.set(order.ids)],
        })
        tx._set_pending()
        return tx

    def _page(self, record):
        response = self.url_open(record.get_portal_url())
        self.assertEqual(response.status_code, 200)
        return html.fromstring(response.content)

    def _box(self, doc):
        """(heading shown, message text, amount due text) of the payment box."""
        details = doc.xpath("//div[@id='o_payment_status_message_details']")
        self.assertEqual(len(details), 1, "The payment box is shown")
        amount = details[0].xpath(".//strong[@name='cod_amount_due']")
        return (
            bool(doc.xpath("//h1[contains(., 'Finalize your payment')]")),
            ' '.join(details[0].text_content().split()),
            ' '.join(amount[0].text_content().split()) if amount else None,
        )

    def _pay(self, amount):
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=self.invoice.ids,
        ).create({'amount': amount})._create_payments()

    def assertAmount(self, shown, amount):
        """`shown` is the monetary text of the page, e.g. "$ 1,099.00"."""
        self.assertIsNotNone(shown, "The amount due is shown")
        self.assertAlmostEqual(float(re.sub(r'[^0-9.]', '', shown)), amount)

    def test_invoice_page(self):
        self._pay(1000.0)
        heading, message, amount = self._box(self._page(self.invoice))
        self.assertTrue(heading, "Something is still due")
        self.assertNotIn(COD_MESSAGE, message)
        self.assertAmount(amount, 99.0)
        self.assertIn(f'Reference Number: {self.tx._get_communication()}', message)
        self.assertNotIn('Communication:', message)

        self._pay(99.0)
        self.assertEqual(self.invoice.payment_state, self.env['account.move']._get_invoice_in_payment_state())
        heading, message, amount = self._box(self._page(self.invoice))
        self.assertFalse(heading, "Nothing left to finalize on a paid invoice")
        self.assertNotIn(COD_MESSAGE, message)
        self.assertAmount(amount, 0.0)

    def test_order_page(self):
        heading, message, amount = self._box(self._page(self.order))
        self.assertTrue(heading)
        self.assertNotIn(COD_MESSAGE, message)
        self.assertAmount(amount, 1099.0)
        self.assertIn('Reference Number:', message)

        self._pay(1099.0)
        heading, _message, amount = self._box(self._page(self.order))
        self.assertFalse(heading)
        self.assertAmount(amount, 0.0)

    def test_other_custom_provider_keeps_its_message(self):
        """Wire transfer instructions aren't replaced."""
        transfer = self._create_provider('wire_transfer', TRANSFER_MESSAGE)
        order = self.order.copy()
        order.action_confirm()
        self._create_pending_tx(transfer, order)
        order._portal_ensure_token()
        heading, message, amount = self._box(self._page(order))
        self.assertTrue(heading)
        self.assertIn(TRANSFER_MESSAGE, message)
        self.assertIsNone(amount)
        self.assertIn('Reference Number:', message)

    def test_order_amount_due(self):
        order = self.order.copy()
        order.action_confirm()
        self.assertEqual(order._get_portal_amount_due(), 1099.0)

        invoice = order._create_invoices()
        invoice.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({'amount': 300.0})._create_payments()
        self.assertEqual(order._get_portal_amount_due(), 799.0, "Paid on the invoice")

        online = self.env['payment.transaction'].create({
            'provider_id': self.cod.id,
            'payment_method_id': self.cod.payment_method_ids[:1].id,
            'amount': 1099.0,
            'currency_id': order.currency_id.id,
            'partner_id': order.partner_id.id,
            'reference': f'{order.name}-online',
            'sale_order_ids': [Command.set(order.ids)],
        })
        online._set_done()
        self.assertEqual(order._get_portal_amount_due(), 0.0, "Paid online, not counted twice")

    def test_other_pages_renamed(self):
        for xmlid in ('account.portal_invoice_success', 'website_sale.payment_confirmation_status'):
            with self.subTest(view=xmlid):
                arch = self.env.ref(xmlid).get_combined_arch()
                self.assertIn('Reference Number: ', arch)
                self.assertNotIn('Communication: ', arch)
