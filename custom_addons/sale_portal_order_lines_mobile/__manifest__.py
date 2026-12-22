{
    'name': 'Sales: Order Lines Readable on Phones',
    'version': '19.0.1.0.0',
    'summary': 'On phones, the customer\'s order page shows each product name on its own full-width '
               'line, with the quantity and amount below it',
    'description': """
On the sales order page of the customer portal, the products table has three
columns on a phone: product, quantity and amount. The eCommerce app also caps
a product name at a third of the screen width (35vw), so a long name such as
"Vivo X300 Pro 5G (16GB RAM + 512GB ROM) | 200MP ZEISS APO ..." wrapped every
two or three words, nine lines high.

With this module, below 576 px (phones held upright) each line of the table
is shown as:

    Product name, over the full width
    1.00 Units                     199,999.00 Rs

Section and note lines keep their name and total on one row. Column headings
are not shown there, as the layout makes them clear. Wider screens keep the
table as it was.
""",
    'category': 'Sales/Sales',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['sale'],
    'assets': {
        'web.assets_frontend': [
            'sale_portal_order_lines_mobile/static/src/scss/sale_portal_order_lines.scss',
        ],
    },
    'installable': True,
}
