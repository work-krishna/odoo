{
    'name': 'Shop: Confetti after the Order',
    'version': '19.0.1.0.0',
    'summary': 'Party popper confetti over the order confirmation page when the order went through',
    'description': """
When a customer's order went through (paid, to be paid on delivery, or nothing
to pay), confetti pops over the confirmation page (/shop/confirmation): two
party poppers in the bottom corners shoot paper pieces and curly streamers up
into the page, smaller pops burst here and there, then everything flutters
down. It lasts a few seconds and the page can be used meanwhile.

- In the website's theme colors (the first two colors of the editor's
  palette), plus gold.
- Once per order: not again when the page is refreshed or shown again with
  the Back button.
- Not shown to visitors whose device asks for less animation (reduce motion
  setting).
- Can be turned off per website in Website > Configuration > Settings >
  Order Confirmation.

Uses the "order went through" check and the place of the "Shop more" button
from Shop: Shop More and Redirect after the Order.
""",
    'category': 'Website/Website',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['website_sale_confirmation_redirect'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_sale_confirmation_confetti/static/src/js/**/*',
            'website_sale_confirmation_confetti/static/src/interactions/**/*',
            'website_sale_confirmation_confetti/static/src/scss/**/*',
        ],
        'web.assets_tests': [
            'website_sale_confirmation_confetti/static/tests/tours/**/*',
        ],
    },
    'installable': True,
}
