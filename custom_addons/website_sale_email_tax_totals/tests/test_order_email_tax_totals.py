import re

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools.misc import file_open

from odoo.addons.sale.tests.common import SaleCommon
from odoo.addons.website_sale_email_tax_totals.models.mail_template import STOCK_TOTALS, TAX_TOTALS, TEMPLATE_XMLID


@tagged('post_install', '-at_install')
class TestOrderEmailTaxTotals(SaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = cls.env.ref(TEMPLATE_XMLID)
        cls.website = cls.env['website'].create({'name': 'Test Shop'})
        cls.vat_group, cls.exempt_group = cls.env['account.tax.group'].create([
            {'name': 'VAT 13%', 'preceding_subtotal': 'Taxable Amount', 'sequence': 1},
            {'name': 'VAT 0% / Exempt', 'preceding_subtotal': 'Taxable Amount', 'sequence': 2},
        ])
        cls.vat, cls.exempt = cls.env['account.tax'].create([
            {'name': '13%', 'amount': 13.0, 'type_tax_use': 'sale', 'tax_group_id': cls.vat_group.id},
            {'name': '0%', 'amount': 0.0, 'type_tax_use': 'sale', 'tax_group_id': cls.exempt_group.id},
        ])

    def _order(self, *lines):
        """An order of the website: the email of the others has no product and totals table."""
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'website_id': self.website.id,
            'order_line': [
                Command.create({
                    'product_id': self.product.id,
                    'product_uom_qty': qty,
                    'price_unit': price,
                    'tax_ids': [Command.set(taxes.ids)],
                })
                for qty, price, taxes in lines
            ],
        })

    def _email_text(self, order):
        """The rendered email body as text, one cell per line."""
        html = self.template._render_field('body_html', order.ids)[order.id]
        text = re.sub(r'<[^>]+>', '\n', str(html)).replace('&nbsp;', ' ').replace('\xa0', ' ')
        return '\n'.join(line.strip() for line in text.splitlines() if line.strip())

    def _totals(self, order):
        """The rows of the email's totals table, up to the Total: [(label, amount)]."""
        rows = re.findall(r'^([^\n]+:)\n([^\n]*\d[^\n]*)$', self._email_text(order), flags=re.M)
        labels = [label for label, _amount in rows]
        self.assertIn('Total:', labels)
        return rows[:labels.index('Total:') + 1]

    def test_stock_totals_are_those_of_the_sales_app(self):
        """The table replaced on install is the one the Sales app puts in the template: if the
        Sales app changes it, this module would leave the email alone."""
        with file_open('sale/data/mail_template_data.xml') as file:
            self.assertEqual(file.read().count(STOCK_TOTALS), 1)

    def test_installed_template_has_pdf_totals(self):
        body = self.template.body_html
        self.assertEqual(body.count(TAX_TOTALS), 1)
        self.assertNotIn(STOCK_TOTALS, body)

    def test_email_lists_the_lines_of_the_pdf(self):
        order = self._order((2, 100.0, self.vat))
        self.assertEqual(self._totals(order), [
            ('Taxable Amount:', '$ 200.00'),
            ('VAT 13%:', '$ 26.00'),
            ('Total:', '$ 226.00'),
        ])
        text = self._email_text(order)
        self.assertNotIn('Untaxed Amount', text)
        self.assertNotIn('Taxes:', text)

    def test_tax_groups_sharing_a_subtotal(self):
        """Two tax groups with the same Preceding Subtotal: one subtotal, then the tax of each."""
        order = self._order((1, 100.0, self.vat), (1, 50.0, self.exempt))
        self.assertEqual(self._totals(order), [
            ('Taxable Amount:', '$ 150.00'),
            ('VAT 13% on $ 100.00:', '$ 13.00'),
            ('VAT 0% / Exempt on $ 50.00:', '$ 0.00'),
            ('Total:', '$ 163.00'),
        ])

    def test_tax_group_without_preceding_subtotal(self):
        self.vat_group.preceding_subtotal = False
        order = self._order((1, 100.0, self.vat))
        self.assertEqual(self._totals(order), [
            ('Untaxed Amount:', '$ 100.00'),
            ('VAT 13%:', '$ 13.00'),
            ('Total:', '$ 113.00'),
        ])

    def test_untaxed_order_shows_the_total_alone(self):
        """As in the PDF, an order without taxes has no subtotal and no tax line."""
        order = self._order((1, 100.0, self.env['account.tax']))
        self.assertEqual(self._totals(order), [('Total:', '$ 100.00')])

    def test_uninstall_puts_back_the_original_table(self):
        MailTemplate = self.env['mail.template']
        order = self._order((2, 100.0, self.vat))

        MailTemplate._website_sale_email_tax_totals_restore()
        self.assertEqual(self.template.body_html.count(STOCK_TOTALS), 1)
        self.assertNotIn(TAX_TOTALS, self.template.body_html)
        self.assertEqual(self._totals(order), [
            ('Untaxed Amount:', '$ 200.00'),
            ('Taxes:', '$ 26.00'),
            ('Total:', '$ 226.00'),
        ])

        # Upgrading the module after a "Reset Template" changes it again, once.
        MailTemplate._website_sale_email_tax_totals_apply()
        MailTemplate._website_sale_email_tax_totals_apply()
        self.assertEqual(self.template.body_html.count(TAX_TOTALS), 1)
        self.assertNotIn(STOCK_TOTALS, self.template.body_html)

    def test_hand_edited_table_is_left_alone(self):
        edited = str(self.template.body_html).replace(TAX_TOTALS, '<p>Totals edited by hand</p>')
        self.template.update_field_translations('body_html', {'en_US': edited})

        with self.assertLogs('odoo.addons.website_sale_email_tax_totals.models.mail_template', 'WARNING'):
            self.env['mail.template']._website_sale_email_tax_totals_restore()
        self.assertEqual(self.template.body_html, edited)
