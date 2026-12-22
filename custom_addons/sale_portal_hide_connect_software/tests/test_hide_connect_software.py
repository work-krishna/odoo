from odoo.tests import HttpCase, tagged

from odoo.addons.sale.tests.common import SaleCommon


@tagged('post_install', '-at_install')
class TestHideConnectSoftware(SaleCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sale_order.action_confirm()
        cls.sale_order._portal_ensure_token()
        # As with an e-invoicing format installed (sale_edi_ubl), which shows the button.
        cls.classPatch(type(cls.env['sale.order']), '_get_edi_builders', lambda self: [object()])

    def _page(self):
        response = self.url_open(self.sale_order.get_portal_url())
        self.assertEqual(response.status_code, 200)
        return response.text

    def test_button_hidden(self):
        page = self._page()
        self.assertIn('id="sales_order_table"', page, "The order page itself renders")
        self.assertNotIn('portal_connect_software_modal_btn', page)
        self.assertNotIn('sale_portal_connect_software_modal', page)
        self.assertNotIn('Connect with your software', page)

    def test_core_shows_it(self):
        """Without this module's view, the patched order does show the button: the test above
        checks something."""
        self.env.ref('sale_portal_hide_connect_software.sale_order_portal_template').active = False
        self.assertIn('portal_connect_software_modal_btn', self._page())
