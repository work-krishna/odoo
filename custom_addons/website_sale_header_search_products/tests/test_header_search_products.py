from lxml import html

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestHeaderSearchProducts(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        # Matches "Contact", like core's "Contact us" page
        cls.product = cls.env['product.template'].create({
            'name': 'Contact Lens Case',
            'is_published': True,
            'website_id': cls.website.id,
            'list_price': 250.0,
        })

    def _header_fields(self):
        page = html.fromstring(self.url_open('/').content)
        return page.xpath("//header[@id='top']//form[contains(@class, 'o_searchbar_form')]")

    def _suggestions(self, search_type, order):
        """What a search field asks for while "Contact" is typed in it."""
        result = self.make_jsonrpc_request('/website/snippet/autocomplete', {
            'search_type': search_type,
            'term': 'Contact',
            'order': order,
            'limit': 5,
            'max_nb_chars': 66,
            'options': {
                'displayImage': True,
                'displayDescription': True,
                'displayExtraLink': True,
                'displayDetail': True,
                'allowFuzzy': True,
            },
        })
        return [r['website_url'] for r in result['results']]

    def test_header_fields(self):
        forms = self._header_fields()
        self.assertEqual(len(forms), 2, "The computer header and the phone header")
        for form in forms:
            self.assertEqual(form.get('action'), '/shop')
            self.assertEqual(form.xpath(".//input[@name='search']/@data-search-type"), ['products'])

    def test_suggestions(self):
        field = self._header_fields()[0].xpath(".//input[@name='search']")[0]
        order = field.get('data-order-by')
        self.assertIn('/contactus', self._suggestions('all', order), "Core's header search finds the page")
        self.assertEqual(self._suggestions(field.get('data-search-type'), order), [self.product.website_url])

    def test_results_page(self):
        response = self.url_open('/shop?search=Contact')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Contact Lens Case', response.text)
