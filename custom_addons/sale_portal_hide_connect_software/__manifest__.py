{
    'name': 'Sales: No "Connect with your software!" Button',
    'version': '19.0.1.0.0',
    'summary': 'Removes the "Connect with your software!" button from the customer\'s order page',
    'description': """
When an e-invoicing format is installed (e.g. "Sale - UBL"), the sales order
page of the customer portal shows a "Connect with your software!" button. It
opens a window explaining how to import the order into the customer's own
Odoo, or to download it as an XML file. Shop customers have no use for it.

This module removes the button and its window, on every screen size. Nothing
else changes; the download address itself still works for anyone who has it.
""",
    'category': 'Sales/Sales',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['sale'],
    'data': [
        'views/sale_portal_templates.xml',
    ],
    'installable': True,
}
