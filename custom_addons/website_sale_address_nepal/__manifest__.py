# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "Nepal Delivery Addresses",
    'version': '1.0',
    'category': 'Website/Website',
    'summary': "Nepal-only customer addresses: province, district and NCM delivery area are mandatory.",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'depends': ['website_sale_ncm'],
    'data': [
        'views/address_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_sale_address_nepal/static/src/interactions/*.js',
            'website_sale_address_nepal/static/src/scss/*.scss',
        ],
        'web.assets_tests': [
            'website_sale_address_nepal/static/tests/tours/*.js',
        ],
    },
    'post_init_hook': '_post_init_hook',
    'uninstall_hook': '_uninstall_hook',
    'author': "Krishna Kumar Sah",
    'license': 'LGPL-3',
}
