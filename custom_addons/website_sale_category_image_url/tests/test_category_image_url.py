import base64
import io

from PIL import Image

from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.website_sale.tests.common import WebsiteSaleCommon


@tagged('post_install', '-at_install')
class TestCategoryImageUrl(HttpCase, WebsiteSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('website_sale.products_categories_top').active = True
        picture = io.BytesIO()
        Image.new('RGB', (1024, 1024), '#c0392b').save(picture, 'PNG')
        cls.category, cls.category_without_picture = cls.env['product.public.category'].create([
            {'name': 'Pictured Category', 'image_1920': base64.b64encode(picture.getvalue())},
            {'name': 'Plain Category'},
        ])
        # Visitors only see the categories which have published products
        cls.env['product.template'].create([{
            'name': f'Product of {category.name}',
            'list_price': 100,
            'website_published': True,
            'public_categ_ids': [Command.link(category.id)],
        } for category in cls.category + cls.category_without_picture])

    def _picture_url(self, field):
        return f'/web/image/product.public.category/{self.category.id}/{field}?unique='

    def test_picture_is_linked(self):
        html = self.url_open('/shop').text
        self.assertIn(self._picture_url('image_128'), html)
        self.assertNotIn('data:image/png;base64', html)
        self.assertIn('o_wsale_filmstrip_placeholder', html, "A category without picture keeps its placeholder")
        self.assertNotIn(f'/web/image/product.public.category/{self.category_without_picture.id}/', html)

    def test_cover_style_links_larger_picture(self):
        self.env.ref('website_sale.filmstrip_categories_large_images').active = True
        html = self.url_open('/shop').text
        self.assertIn(self._picture_url('image_512'), html)
        self.assertNotIn(self._picture_url('image_128'), html)
        self.assertNotIn('data:image/png;base64', html)

    def test_visitor_keeps_the_picture(self):
        html = self.url_open('/shop').text
        start = html.index(self._picture_url('image_128'))
        url = html[start:start + len(self._picture_url('image_128')) + 7]
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        # The picture itself, not the "no image" one sent when access is refused
        self.assertEqual(Image.open(io.BytesIO(response.content)).size, (128, 128))
        self.assertIn('immutable', response.headers['Cache-Control'])
