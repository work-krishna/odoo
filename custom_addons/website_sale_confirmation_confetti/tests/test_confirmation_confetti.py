from odoo.tests import tagged

from odoo.addons.website_sale_confirmation_redirect.tests.common import ConfirmationPageCommon


@tagged('post_install', '-at_install')
class TestConfirmationConfetti(ConfirmationPageCommon):

    def test_confetti_when_order_placed(self):
        self.assertTrue(self.website.confirmation_confetti, "On by default")
        self.assertEqual(self._get_block().get('data-confetti-order'), str(self.cart.id))

    def test_confetti_turned_off_in_settings(self):
        self.env['res.config.settings'].create({
            'website_id': self.website.id,
            'confirmation_confetti': False,
        }).execute()
        self.assertFalse(self.website.confirmation_confetti)
        block = self._get_block()
        self.assertIsNotNone(block, "The Shop more button stays")
        self.assertIsNone(block.get('data-confetti-order'))

    def test_no_confetti_when_payment_failed(self):
        self.tx.state = 'error'
        self.assertIsNone(self._get_block())

    def test_confetti_tour(self):
        # No redirect during the tour
        self.website.confirmation_redirect_delay = 0
        self.start_tour('/shop/confirmation', 'website_sale_confirmation_confetti')
