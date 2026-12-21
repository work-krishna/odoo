from psycopg2 import IntegrityError

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import ConfirmationPageCommon

COUNTDOWN_XPATH = ".//span[contains(concat(' ', @class, ' '), ' o_wsale_confirmation_countdown ')]"


@tagged('post_install', '-at_install')
class TestConfirmationRedirect(ConfirmationPageCommon):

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
