{
    'name': 'Shop: Choose Gift Cards and a Discount in the Cart',
    'version': '19.0.1.0.0',
    'summary': 'Customers tick the gift cards to use and pick one Discount & Loyalty offer in the cart; all gift cards and the best offer are selected to start with',
    'description': """
The order summary of the cart and checkout lists, next to the promo code box:

- Gift Cards: the customer's own gift cards and those whose code they entered,
  to tick. All of them are ticked to start with, the ones that expire first
  being used first. A card that the order doesn't need stays untouched.
- Discount & Loyalty: the promotions, promo codes, coupons and loyalty rewards
  that apply to the cart, of which the customer picks one, or none. The one
  that takes the most off the order is selected to start with, and again when
  the cart changes, until the customer picks one themselves.

The promo code box stays: a code entered there joins the list and is picked.

A promo code is a secret until it is shared, so its program is only listed for
everyone when "Offer in Cart" is ticked on the program. Otherwise customers
have to enter the code first.

eWallets keep Odoo's own "Use" button.
""",
    'category': 'Website/Website',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['website_sale_loyalty'],
    'data': [
        'views/loyalty_program_views.xml',
        'views/templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_sale_loyalty_cart_choice/static/src/interactions/**/*',
            'website_sale_loyalty_cart_choice/static/src/scss/**/*',
        ],
        'web.assets_tests': [
            'website_sale_loyalty_cart_choice/static/tests/tours/**/*',
        ],
    },
    'installable': True,
}
