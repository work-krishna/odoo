from odoo.tests import HttpCase, tagged

from odoo.addons.sale.tests.common import SaleCommon

LONG_NAME = (
    'Vivo X300 Pro 5G (16GB RAM + 512GB ROM) | 200MP ZEISS APO Telephoto Camera | '
    '6510mAh Battery | Dimensity 9500 | Official Warranty (Dune Brown)'
)

CHECK = """
    const table = document.querySelector("#sales_order_table");
    const row = table.querySelector("tr[name=tr_product]");
    const rect = (name) => row.querySelector(`td[name=${name}]`).getBoundingClientRect();
    const name = rect("td_product_name");
    const quantity = rect("td_product_quantity");
    const amount = rect("td_product_subtotal");
    const fail = (message) => { throw new Error(message); };
    if (%(phone)s) {
        const rowRect = row.getBoundingClientRect();
        getComputedStyle(table.tHead).display === "none" || fail("column headings shown");
        name.width >= rowRect.width - 1 || fail(`name ${name.width}px wide in a ${rowRect.width}px row`);
        const text = row.querySelector("td[name=td_product_name] > *").getBoundingClientRect();
        text.width >= name.width * 0.8 || fail(`name text capped at ${text.width}px`);
        quantity.top >= name.bottom - 1 || fail("quantity not under the name");
        Math.abs(quantity.top - amount.top) <= 1 || fail("quantity and amount not on one line");
        amount.right >= rowRect.right - 1 || fail("amount not at the end of the line");
    } else {
        getComputedStyle(table.tHead).display === "table-header-group" || fail("headings hidden");
        Math.abs(quantity.top - name.top) <= 1 || fail("not a table row any more");
    }
    console.log("test successful");
"""


class OrderLinesCommon(SaleCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product.name = LONG_NAME
        cls.sale_order.action_confirm()
        cls.sale_order._portal_ensure_token()


@tagged('post_install', '-at_install')
class TestOrderLinesPhone(OrderLinesCommon):
    browser_size = '412x900'

    def test_stacked_lines(self):
        self.browser_js(self.sale_order.get_portal_url(), CHECK % {'phone': 'true'})


@tagged('post_install', '-at_install')
class TestOrderLinesDesktop(OrderLinesCommon):
    browser_size = '1366x900'

    def test_table_unchanged(self):
        self.browser_js(self.sale_order.get_portal_url(), CHECK % {'phone': 'false'})
