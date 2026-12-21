from lxml import html
from psycopg2 import IntegrityError

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.website_sale.tests.common import WebsiteSaleCommon

BLOCK_XPATH = "//div[contains(concat(' ', @class, ' '), ' o_wsale_confirmation_continue ')]"
COUNTDOWN_XPATH = ".//span[contains(concat(' ', @class, ' '), ' o_wsale_confirmation_countdown ')]"


@tagged('post_install', '-at_install')
class TestConfirmationRedirect(PaymentHttpCommon, WebsiteSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website.confirmation_redirect_delay = 10
        cls.tx = cls.env['payment.transaction'].create({
            'payment_method_id': cls.payment_method_id,
            'amount': cls.cart.amount_total,
            'currency_id': cls.cart.currency_id.id,
            'provider_id': cls.provider.id,
            'reference': cls.reference,
            'operation': 'online_redirect',
            'partner_id': cls.cart.partner_id.id,
            'sale_order_ids': [Command.set(cls.cart.ids)],
            'state': 'pending',
        })
        # The order shown on the confirmation page
        cls.last_order = cls.cart

    def authenticate(self, user, password, **kwargs):
        # The confirmation page shows the order that the session checked out last
        kwargs['session_extra'] = {
            **(kwargs.get('session_extra') or {}),
            'sale_last_order_id': self.last_order.id,
        }
        return super().authenticate(user, password, **kwargs)

    def _get_block(self):
        """Open the confirmation page as a visitor, return its "Shop more" block or None."""
        self.env.flush_all()
        self.authenticate(None, None)
        response = self.url_open('/shop/confirmation', allow_redirects=False)
        self.assertEqual(response.status_code, 200)
        blocks = html.fromstring(response.content).xpath(BLOCK_XPATH)
        self.assertLessEqual(len(blocks), 1)
        return blocks[0] if blocks else None

    def test_order_placed_shows_shop_more_and_countdown(self):
        block = self._get_block()
        self.assertIsNotNone(block)
        self.assertEqual(block.get('data-redirect-delay'), '10')
        self.assertEqual(block.get('data-redirect-url'), '/')
        shop_more = block.xpath('.//a[@href="/shop"]')
        self.assertEqual(len(shop_more), 1)
        self.assertEqual(shop_more[0].text_content().strip(), 'Shop more')
        countdown = block.xpath(COUNTDOWN_XPATH)
        self.assertEqual(countdown[0].text_content().strip(), '10')

    def test_delay_set_in_settings(self):
        self.env['res.config.settings'].create({
            'website_id': self.website.id,
            'confirmation_redirect_delay': 25,
        }).execute()
        self.assertEqual(self.website.confirmation_redirect_delay, 25)
        self.assertEqual(self._get_block().get('data-redirect-delay'), '25')

    def test_zero_delay_keeps_the_button_only(self):
        self.website.confirmation_redirect_delay = 0
        block = self._get_block()
        self.assertIsNotNone(block)
        self.assertTrue(block.xpath('.//a[@href="/shop"]'))
        self.assertIsNone(block.get('data-redirect-delay'))
        self.assertIsNone(block.get('data-redirect-url'))
        self.assertFalse(block.xpath(COUNTDOWN_XPATH))

    def test_placed_payment_states(self):
        for state in ('pending', 'authorized', 'done'):
            with self.subTest(state=state):
                # Allows the 'authorized' state; computed, not stored: lost after each request
                self.provider.support_manual_capture = 'full_only'
                self.tx.state = state
                self.assertIsNotNone(self._get_block())

    def test_failed_payment_has_no_block(self):
        for state in ('cancel', 'error'):
            with self.subTest(state=state):
                self.tx.state = state
                self.assertIsNone(self._get_block())

    def test_payment_amount_mismatch_has_no_block(self):
        # The page warns that the order can't be confirmed
        self.tx.write({'state': 'done', 'amount': self.cart.amount_total - 1})
        self.assertIsNone(self._get_block())

    def test_nothing_to_pay(self):
        self.last_order = self._create_so(order_line=[
            Command.create({'product_id': self.product.id, 'price_unit': 0}),
        ])
        self.assertFalse(self.last_order.amount_total)
        self.assertIsNotNone(self._get_block())

    @mute_logger('odoo.sql_db')
    def test_negative_delay_refused(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.website.confirmation_redirect_delay = -1
            self.env.flush_all()

    def test_tour_redirects_to_home_page(self):
        self.website.confirmation_redirect_delay = 2
        self.start_tour('/shop/confirmation', 'website_sale_confirmation_redirect')

    def test_tour_stay_on_page(self):
        self.website.confirmation_redirect_delay = 2
        self.start_tour('/shop/confirmation', 'website_sale_confirmation_redirect_stay')
