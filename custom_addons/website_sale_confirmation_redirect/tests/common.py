from lxml import html

from odoo.fields import Command

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.website_sale.tests.common import WebsiteSaleCommon

BLOCK_XPATH = "//div[contains(concat(' ', @class, ' '), ' o_wsale_confirmation_continue ')]"


class ConfirmationPageCommon(PaymentHttpCommon, WebsiteSaleCommon):
    """An order whose payment is pending (e.g. cash on delivery), shown on the confirmation page
    of the visitor sessions of the test, as after a checkout."""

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
