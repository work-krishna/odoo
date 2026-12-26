from datetime import timedelta

from odoo import fields
from odoo.fields import Command

from odoo.addons.website_sale.tests.common import WebsiteSaleCommon


class CartChoiceCommon(WebsiteSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Program = cls.env['loyalty.program']
        cls.Program.search([]).action_archive()
        cls.env['product.pricelist'].search([]).action_archive()
        cls.phone = cls._create_product(name="Magic Phone", list_price=1000, taxes_id=[Command.clear()])
        cls.case = cls._create_product(name="Phone Case", list_price=100, taxes_id=[Command.clear()])
        cls.customer = cls.env['res.partner'].create({'name': "Customer", 'email': 'c@example.com'})

        cls.gift_program = cls.Program.create({
            'name': "Gift Cards",
            'program_type': 'gift_card',
            'applies_on': 'future',
            'trigger': 'auto',
            'rule_ids': [Command.create({
                'reward_point_mode': 'money', 'reward_point_amount': 1,
                'product_ids': [Command.set(cls.env.ref('loyalty.gift_card_product_50').ids)],
            })],
            'reward_ids': [Command.create({
                'reward_type': 'discount', 'discount_mode': 'per_point', 'discount': 1,
                'discount_applicability': 'order', 'required_points': 1, 'description': "Gift Card",
            })],
        })
        cls.code_10 = cls._create_discount("Brand 10%", 10, code='BRAND10')
        cls.code_5 = cls._create_discount("Newsletter 5%", 5, code='NEWS5')

    @classmethod
    def _create_discount(cls, name, discount, code=None, mode='percent', rule=None, **values):
        """A promo code, or an automatic promotion without a code."""
        return cls.Program.create({
            'name': name,
            'program_type': 'promo_code' if code else 'promotion',
            'applies_on': 'current',
            'trigger': 'with_code' if code else 'auto',
            'rule_ids': [Command.create({
                'mode': 'with_code' if code else 'auto', 'code': code, **(rule or {}),
            })],
            'reward_ids': [Command.create({
                'reward_type': 'discount', 'discount': discount, 'discount_mode': mode,
                'discount_applicability': 'order', 'description': name,
            })],
            **values,
        })

    @classmethod
    def _create_gift_card(cls, points, partner=None, expires_in=None):
        return cls.env['loyalty.card'].create({
            'program_id': cls.gift_program.id,
            'partner_id': (cls.customer if partner is None else partner).id,
            'points': points,
            'expiration_date': expires_in is not None and (
                fields.Date.today() + timedelta(days=expires_in)
            ),
        })

    def _create_cart(self, products=None, partner=None):
        return self._create_so(
            partner_id=(partner or self.customer).id,
            order_line=[
                Command.create({'product_id': product.id}) for product in products or self.phone
            ],
        )
