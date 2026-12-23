import base64
import io

from lxml import html
from PIL import Image

from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.sale_order_confirmation.tests.common import OrderConfirmationCommon

LONG_NAME = (
    'Vivo X300 Pro 5G (16GB RAM + 512GB ROM) | 200MP ZEISS APO Telephoto Camera | '
    '6510mAh Battery | Dimensity 9500 | Official Warranty (Dune Brown)'
)


def find(node, *classes):
    """The elements under `node` that have all these classes."""
    tests = ' and '.join(f"contains(concat(' ', normalize-space(@class), ' '), ' {cls} ')" for cls in classes)
    return node.xpath(f'.//*[{tests}]')


def text(node, *classes):
    """The text of the first element under `node` with these classes."""
    return find(node, *classes)[0].text_content().strip()


class MyOrdersCardsCommon(HttpCase, OrderConfirmationCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_user = cls.env['res.users'].create({
            'login': 'sita',
            'password': 'sita-secret-1234',
            'partner_id': cls.customer.id,
            'group_ids': [Command.set([cls.env.ref('base.group_portal').id])],
        })
        cls.product.name = LONG_NAME
        cls.others = cls.env['product.product'].create([{
            'name': name,
            'type': 'consu',
            'list_price': price,
            'taxes_id': [Command.clear()],
            'is_published': False,
        } for name, price in (("Freebuds 7i", 200.0), ("Honor X6d", 300.0), ("Band 11", 50.0))])
        picture = io.BytesIO()
        Image.new('RGB', (200, 200), (200, 30, 30)).save(picture, 'PNG')
        cls.others[0].image_1920 = base64.b64encode(picture.getvalue())
        delivery_product = cls.env['product.product'].create({
            'name': "Home delivery", 'type': 'service', 'taxes_id': [Command.clear()],
        })
        cls.carrier = cls.env['delivery.carrier'].create({
            'name': "Home delivery (Nepal Can Move)",
            'product_id': delivery_product.id,
            'delivery_type': 'fixed',
            'fixed_price': 99.0,
        })

    def _big_order(self):
        """4 products (2 of the first) and a delivery charge, confirmed."""
        order = self._order(order_line=[
            Command.create({'product_id': self.product.id, 'product_uom_qty': 2}),
            *[Command.create({'product_id': product.id, 'product_uom_qty': 1}) for product in self.others],
        ])
        order.set_delivery_line(self.carrier, 99.0)
        order.action_confirm()
        return order

    def _cancelled_order(self):
        order = self._order()
        order.action_confirm()
        self._cancel(order)
        return order


@tagged('post_install', '-at_install')
class TestMyOrdersCards(MyOrdersCardsCommon):

    def test_cards(self):
        big = self._big_order()
        cancelled = self._cancelled_order()
        cart = self._order()
        cart.order_line.unlink()
        cart.action_cancel()  # what checkout does to a cart it merged into another
        quote = self._order(website_id=False)
        quote.action_quotation_sent()
        self.authenticate('sita', 'sita-secret-1234')

        page = html.fromstring(self.url_open('/my/orders').text)
        cards = find(page, 'o_portal_card')
        refs = [text(card, 'o_portal_card_ref') for card in cards]
        self.assertEqual(sorted(refs), sorted([big.name, cancelled.name]), "no cart, no quotation")
        self.assertFalse(find(page, 'o_portal_my_doc_table'), "the table is gone")

        card = cards[refs.index(big.name)]
        self.assertEqual(find(card, 'o_portal_card_ref')[0].get('href'), big.get_portal_url())
        products = [line for line in find(card, 'o_portal_card_line') if 'o_portal_card_line_other' not in line.get('class')]
        self.assertEqual(len(products), 3)
        self.assertEqual(text(products[0], 'o_portal_card_name'), LONG_NAME)
        self.assertIn('Qty: 2', text(products[0], 'o_portal_card_calc'))
        self.assertIn('2,000.00', text(products[0], 'o_portal_card_amount'))
        self.assertEqual(text(card, 'o_portal_card_more'), '+ 1 more item')
        delivery = find(card, 'o_portal_card_line_other')
        self.assertEqual(len(delivery), 1)
        self.assertEqual(text(delivery[0], 'o_portal_card_name'), "Home delivery (Nepal Can Move)")
        self.assertIn('99.00', delivery[0].text_content())
        self.assertIn('2,649.00', text(card, 'o_portal_card_total'))
        self.assertTrue(find(card, 'o_order_status_badge', 'text-bg-info'))

        card = cards[refs.index(cancelled.name)]
        self.assertIn('o_portal_card_muted', card.get('class'))
        self.assertEqual(text(card, 'o_order_status_badge'), "Cancelled")

        # The picture of an unpublished product opens with its token, even signed out; without
        # the token Odoo answers with its placeholder.
        image_url = find(products[1], 'o_portal_card_img')[0].get('src')
        self.assertIn(f'/product.product/{self.others[0].id}/image_128', image_url)
        self.authenticate(None, None)
        picture = self.url_open(image_url)
        self.assertEqual(picture.status_code, 200)
        self.assertEqual(picture.content, base64.b64decode(self.others[0].image_128))
        placeholder = self.url_open(image_url.split('&access_token=')[0])
        self.assertNotEqual(placeholder.content, picture.content)

    def test_free_delivery(self):
        order = self._order()
        order.set_delivery_line(self.carrier, 0.0)
        order.action_confirm()
        self.authenticate('sita', 'sita-secret-1234')
        page = html.fromstring(self.url_open('/my/orders').text)
        self.assertEqual(text(find(page, 'o_portal_card_line_other')[0], 'o_portal_card_amount'), "Free")


LAYOUT_CHECK = """
    const fail = (message) => { throw new Error(message); };
    const card = document.querySelector(".o_portal_card");
    card || fail("no card");
    const box = (selector, root = card) => root.querySelector(selector).getBoundingClientRect();
    const sameRow = (a, b) => Math.abs((a.top + a.bottom) / 2 - (b.top + b.bottom) / 2) <= 2;
    const ref = box(".o_portal_card_ref"), date = box(".o_portal_card_date");
    const status = box(".o_portal_card_status"), total = box(".o_portal_card_total");
    const line = card.querySelector(".o_portal_card_line:not(.o_portal_card_line_other)");
    const img = box(".o_portal_card_img", line), name = box(".o_portal_card_name", line);
    const calc = box(".o_portal_card_calc", line), amount = box(".o_portal_card_amount", line);
    const cardBox = card.getBoundingClientRect();
    cardBox.right <= document.documentElement.clientWidth + 1 || fail("card wider than the screen");
    name.height <= 3 * parseFloat(getComputedStyle(line.querySelector(".o_portal_card_name")).lineHeight)
        || fail(`name ${name.height}px high`);
    img.width >= 40 || fail("no picture");
    const calcLine = parseFloat(getComputedStyle(line.querySelector(".o_portal_card_calc")).lineHeight);
    calc.height < 1.5 * calcLine || fail("unit price and quantity broken over two lines");
    if (%(phone)s) {
        sameRow(ref, status) || fail("reference and status not on one line");
        sameRow(date, total) || fail("date and total not on one line");
        date.top >= ref.bottom - 1 || fail("date not under the reference");
        calc.top >= name.bottom - 1 || fail("unit price not under the name");
        sameRow(calc, amount) || amount.top >= calc.bottom - 1 || fail("amount above the unit price");
        Math.abs(amount.right - name.right) <= 2 || fail("amount not at the end of the line");
        calc.left >= img.right || fail("unit price under the picture");
    } else {
        sameRow(ref, date) && sameRow(date, status) && sameRow(status, total) || fail("header not one row");
        sameRow(name, calc) && sameRow(calc, amount) || fail("product not one row");
    }
    total.right <= cardBox.right && amount.right <= cardBox.right || fail("amount cut off");
    console.log("test successful");
"""


class MyOrdersLayoutCommon(MyOrdersCardsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product.list_price = 129999.0  # "129,999.00 × Qty: 2" and "= 259,998.00"


@tagged('post_install', '-at_install')
class TestMyOrdersCardsPhone(MyOrdersLayoutCommon):
    browser_size = '360x800'

    def test_phone_layout(self):
        self._big_order()
        self.browser_js('/my/orders', LAYOUT_CHECK % {'phone': 'true'}, login='sita')


@tagged('post_install', '-at_install')
class TestMyOrdersCardsDesktop(MyOrdersLayoutCommon):
    browser_size = '1366x900'

    def test_desktop_layout(self):
        self._big_order()
        self.browser_js('/my/orders', LAYOUT_CHECK % {'phone': 'false'}, login='sita')
