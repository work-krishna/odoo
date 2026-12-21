{
    'name': 'Shop: Shop More and Redirect after the Order',
    'version': '19.0.1.0.0',
    'summary': 'A "Shop more" button on the order confirmation page, which then takes the customer to the home page after a few seconds',
    'description': """
After an order, the confirmation page (/shop/confirmation) is the end of the
road: the customer can only print the order or leave.

With this module, when the order went through (paid, to be paid on delivery,
or nothing to pay), the page gets:

- a "Shop more" button that opens the shop;
- a countdown, "Redirecting to the home page in 10 s.", after which the
  customer is taken to the home page. A "Stay on this page" link stops it.

The number of seconds is set per website in Website > Configuration >
Settings > Order Confirmation (0: the customer stays on the page, with the
button only).

The countdown waits while the customer is on another tab (for example the
printed order), and doesn't start again when they come back to the page with
the Back button. Nothing changes when the payment failed: the page keeps
showing the error and its buttons to pay again.
""",
    'category': 'Website/Website',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['website_sale'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_sale_confirmation_redirect/static/src/interactions/**/*',
        ],
        'web.assets_tests': [
            'website_sale_confirmation_redirect/static/tests/tours/**/*',
        ],
    },
    'installable': True,
}
