from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests import tagged

from odoo.addons.sale_portal_my_orders_cards.tests.test_my_orders_cards import (
    LONG_NAME,
    MyOrdersCardsCommon,
    find,
    text,
)


class MyInvoicesCardsCommon(MyOrdersCardsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].set_param('account_payment.enable_portal_payment', True)
        (cls.product | cls.others | cls.carrier.product_id).invoice_policy = 'order'
        cls.today = fields.Date.today()

    def _invoice(self, order, days_ago=0):
        """The order's invoice, dated `days_ago` days back and due the same day, posted."""
        invoice = order._create_invoices()
        invoice.write({'invoice_payment_term_id': False, 'invoice_date': self.today - timedelta(days=days_ago)})
        invoice.invoice_date_due = invoice.invoice_date
        invoice.action_post()
        return invoice

    def _register_payment(self, invoice, amount=None):
        values = {'amount': amount} if amount else {}
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create(values)._create_payments()

    def _cards(self, url='/my/invoices'):
        self.authenticate('sita', 'sita-secret-1234')
        page = html.fromstring(self.url_open(url).text)
        cards = find(page, 'o_portal_card_invoice')
        return page, {text(card, 'o_portal_card_ref'): card for card in cards}


@tagged('post_install', '-at_install')
class TestMyInvoicesCards(MyInvoicesCardsCommon):

    def test_cards(self):
        overdue = self._invoice(self._big_order(), days_ago=10)
        paid = self._invoice(self._confirmed(self._order()))
        self._register_payment(paid)
        partial = self._invoice(self._confirmed(self._order()))
        self._register_payment(partial, amount=400.0)
        cod_order = self._order()
        self._checkout_cod(cod_order)  # cash on delivery confirms the order
        self.assertEqual(cod_order.state, 'sale')
        cod = self._invoice(cod_order, days_ago=3)
        refund = paid._reverse_moves()
        refund.action_post()

        page, cards = self._cards()
        self.assertEqual(set(cards), {overdue.name, paid.name, partial.name, cod.name, refund.name})
        self.assertFalse(find(page, 'o_portal_my_doc_table'), "the table is gone")
        status = {name: text(card, 'o_invoice_status_badge') for name, card in cards.items()}
        self.assertEqual(status, {
            overdue.name: "Overdue",
            paid.name: "Paid",
            partial.name: "Partly paid",
            cod.name: "Cash on delivery",
            refund.name: "Refund pending",
        })

        card = cards[overdue.name]
        self.assertEqual(find(card, 'o_portal_card_ref')[0].get('href'), overdue.get_portal_url())
        self.assertTrue(find(card, 'o_portal_card_overdue'), "past due date in red")
        products = [line for line in find(card, 'o_portal_card_line') if 'o_portal_card_line_other' not in line.get('class')]
        self.assertEqual(len(products), 3)
        self.assertEqual(text(products[0], 'o_portal_card_name'), LONG_NAME)
        self.assertIn('Qty: 2', text(products[0], 'o_portal_card_calc'))
        self.assertIn('1,000.00', text(products[0], 'o_portal_card_calc'))
        self.assertIn('2,000.00', text(products[0], 'o_portal_card_amount'))
        self.assertEqual(text(card, 'o_portal_card_more'), '+ 1 more item')
        delivery = find(card, 'o_portal_card_line_other')
        self.assertEqual(len(delivery), 1)
        self.assertTrue(text(delivery[0], 'o_portal_card_name').startswith("Home delivery"))
        self.assertIn('99.00', text(delivery[0], 'o_portal_card_amount'))
        self.assertIn('2,649.00', text(card, 'o_portal_card_total'))
        foot = find(card, 'o_portal_card_foot')[0]
        self.assertIn(overdue.invoice_origin, foot.text_content())
        self.assertTrue(find(foot, 'btn-primary'), "Pay now")

        self.assertFalse(find(cards[paid.name], 'btn-primary'), "nothing to pay")
        self.assertFalse(find(cards[paid.name], 'o_portal_card_overdue'))
        self.assertIn("To pay", text(cards[partial.name], 'o_portal_card_date'))
        self.assertIn("Credit note", text(cards[refund.name], 'o_portal_card_date'))

        # The Overdue invoices filter (the "Invoices to pay" link of /my/home).
        _page, cards = self._cards('/my/invoices?filterby=overdue_invoices')
        self.assertEqual(set(cards), {overdue.name, cod.name})

    def _confirmed(self, order):
        order.action_confirm()
        return order


LAYOUT_CHECK = """
    const fail = (message) => { throw new Error(message); };
    const card = [...document.querySelectorAll(".o_portal_card_invoice")]
        .find((el) => el.querySelector(".o_portal_card_foot .btn"));
    card || fail("no invoice card with Pay now");
    const box = (selector, root = card) => root.querySelector(selector).getBoundingClientRect();
    const sameRow = (a, b) => Math.abs((a.top + a.bottom) / 2 - (b.top + b.bottom) / 2) <= 2;
    const ref = box(".o_portal_card_ref"), date = box(".o_portal_card_date");
    const status = box(".o_portal_card_status"), total = box(".o_portal_card_total");
    const line = card.querySelector(".o_portal_card_line:not(.o_portal_card_line_other)");
    const name = box(".o_portal_card_name", line), calc = box(".o_portal_card_calc", line);
    const amount = box(".o_portal_card_amount", line);
    const cardBox = card.getBoundingClientRect();
    cardBox.right <= document.documentElement.clientWidth + 1 || fail("card wider than the screen");
    const calcLine = parseFloat(getComputedStyle(line.querySelector(".o_portal_card_calc")).lineHeight);
    calc.height < 1.5 * calcLine || fail("unit price and quantity broken over two lines");
    if (%(phone)s) {
        sameRow(ref, status) || fail("number and status not on one line");
        date.top >= ref.bottom - 1 || fail("dates not under the number");
        total.top >= status.bottom - 1 && total.top <= date.bottom || fail("total not beside the dates");
        calc.top >= name.bottom - 1 || fail("unit price not under the name");
    } else {
        sameRow(ref, status) && sameRow(status, total) || fail("header not one row");
        sameRow(name, calc) && sameRow(calc, amount) || fail("product not one row");
    }
    total.right <= cardBox.right && amount.right <= cardBox.right || fail("amount cut off");
    // Pay now and the order link are buttons of their own, not the card's link.
    const button = card.querySelector(".o_portal_card_foot .btn");
    const b = button.getBoundingClientRect();
    document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2).closest(".btn") === button
        || fail("Pay now covered by the card's link");
    const order = card.querySelector(".o_portal_card_foot a:not(.btn)");
    const o = order.getBoundingClientRect();
    document.elementFromPoint(o.left + o.width / 2, o.top + o.height / 2) === order
        || fail("order link covered by the card's link");
    console.log("test successful");
"""


class MyInvoicesLayoutCommon(MyInvoicesCardsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product.list_price = 129999.0

    def _overdue_invoice(self):
        self._invoice(self._big_order(), days_ago=10)


@tagged('post_install', '-at_install')
class TestMyInvoicesCardsPhone(MyInvoicesLayoutCommon):
    browser_size = '360x800'

    def test_phone_layout(self):
        self._overdue_invoice()
        self.browser_js('/my/invoices', LAYOUT_CHECK % {'phone': 'true'}, login='sita')


@tagged('post_install', '-at_install')
class TestMyInvoicesCardsDesktop(MyInvoicesLayoutCommon):
    browser_size = '1366x900'

    def test_desktop_layout(self):
        self._overdue_invoice()
        self.browser_js('/my/invoices', LAYOUT_CHECK % {'phone': 'false'}, login='sita')
