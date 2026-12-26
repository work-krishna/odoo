from odoo.tests import HttpCase, tagged

from odoo.addons.website_sale_loyalty_cart_choice.tests.common import CartChoiceCommon


@tagged('post_install', '-at_install')
class TestCartChoiceTour(HttpCase, CartChoiceCommon):

    def test_choose_in_the_cart(self):
        user = self.env['res.users'].create({
            'name': "Customer", 'login': 'cart_choice', 'password': 'cart_choice',
            'group_ids': [(6, 0, self.env.ref('base.group_portal').ids)],
        })
        (self.code_10 | self.code_5).show_in_cart = True
        self._create_gift_card(100, partner=user.partner_id)
        self._create_cart(partner=user.partner_id)
        self.start_tour('/shop/cart', 'website_sale_loyalty_cart_choice', login='cart_choice')
