import base64

from lxml import html

from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.tools import file_open

SEARCH_LIST = "ul[contains(concat(' ', @class, ' '), ' o_header_mobile_search ')]"


@tagged('post_install', '-at_install')
class TestHeaderMobileSearch(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        # The shop's header (the phone header is the same for all of them), and a
        # square logo like the shop's, not the wide "Your Logo".
        cls._set_views(**{'website.template_header_default': False, 'website.template_header_boxed': True})
        with file_open('web/static/img/odoo-icon-192x192.png', 'rb') as logo:
            cls.website.logo = base64.b64encode(logo.read())
        # With eCommerce, a product suggested for "Contact", with a category and
        # a price, for the layout of its suggestion.
        if 'product.public.category' in cls.env:
            category = cls.env['product.public.category'].create({'name': 'Accessories'})
            cls.env['product.template'].create({
                'name': 'Contact Lens Case',
                'is_published': True,
                'list_price': 250.0,
                'public_categ_ids': [Command.set(category.ids)],
            })

    @classmethod
    def _set_views(cls, **active_by_key):
        """ Like the website editor's options: only for the website, and
        disabling first, as two headers can't be active at once """
        views = cls.env['ir.ui.view'].with_context(website_id=cls.website.id, active_test=False)
        views = views.search([('key', 'in', list(active_by_key))]).filter_duplicate()
        for view in views.sorted(lambda view: active_by_key[view.key]):
            view.active = active_by_key[view.key]

    def _header(self):
        page = html.fromstring(self.url_open('/').content)
        return page.xpath("//header[@id='top']")[0]

    def test_search_field(self):
        header = self._header()
        bar = header.xpath(".//nav[contains(@class, 'o_header_mobile')]")[0]
        field = bar.xpath(
            ".//a[contains(@class, 'navbar-brand')]"
            f"/following-sibling::{SEARCH_LIST}"
            "[following-sibling::ul[contains(@class, 'o_header_mobile_buttons_wrap')]]"
        )
        self.assertTrue(field, "Between the logo and the icons")
        self.assertEqual(len(field[0].xpath('./li')), 1, "Only the search")
        self.assertTrue(field[0].xpath(".//form[contains(@class, 'o_searchbar_form')]//input[@name='search']"))
        self.assertFalse(bar.xpath(".//*[@id='top_menu_collapse_mobile']//input[@name='search']"), "Not in the menu")
        self.assertTrue(
            header.xpath(".//nav[not(contains(@class, 'o_header_mobile'))]//*[contains(@class, 'o_searchbar_form') or @id='o_search_modal']"),
            "The computer header keeps its search",
        )

    def test_search_bar_option(self):
        self._set_views(**{'website.header_search_box': False})
        bar = self._header().xpath(".//nav[contains(@class, 'o_header_mobile')]")[0]
        self.assertFalse(bar.xpath(f".//{SEARCH_LIST}"))
        self.assertFalse(bar.xpath(".//input[@name='search']"))

    def test_tour(self):
        self.browser_size = '360x740'
        self.touch_enabled = True
        self.start_tour('/', 'website_header_mobile_search')

    def test_tour_narrow(self):
        self.browser_size = '320x640'
        self.touch_enabled = True
        self.start_tour('/', 'website_header_mobile_search_narrow')
