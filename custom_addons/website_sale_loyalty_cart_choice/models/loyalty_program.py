from odoo import fields, models


class LoyaltyProgram(models.Model):
    _inherit = 'loyalty.program'

    show_in_cart = fields.Boolean(
        string="Offer in Cart",
        help="List this promo code's discount in the cart of every customer it applies to, without "
             "them having to enter the code. The best offer of the list is selected automatically.",
    )
