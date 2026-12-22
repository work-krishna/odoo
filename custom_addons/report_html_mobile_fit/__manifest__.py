{
    'name': 'Documents: Web View Fits Phones',
    'version': '19.0.1.0.0',
    'summary': 'The web view of invoices and other documents shows at half size on phones, '
               'and the Folder layout\'s header no longer runs over the document title',
    'description': """
The customer portal shows an invoice as its web (HTML) version, in a frame on
the invoice page. The same view opens from Print > Preview in Odoo.

Phones
------
The document is laid out for a sheet of paper. On a phone it was squeezed into
the screen width with its full-size text and pictures, so the product names
wrapped every few words and the header blocks ran into each other.

With this module the document is shown like a page fitted to the screen:

- screens narrower than 576 px (phones held upright): half size;
- 576 to 767 px (phones held sideways, small tablets): three quarters.

Text, logo and pictures shrink together, so the layout is the one of the
printed document. Wider screens and the PDF are unchanged.

Folder layout
-------------
In the web view, the Folder layout keeps 174 px at the top for the company
block (logo, tagline, address) and draws the document title just below,
whatever that block needs. A tall logo or a tagline pushes the block past
that height, onto the title ("Invoice INV/...") and the customer's address.
This happened on computers too.

Here the header takes the height of its content and the title follows it.
The PDF, which has its own header area, is unchanged.
""",
    'category': 'Hidden/Tools',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['web'],
    'data': [
        'views/report_templates.xml',
    ],
    'assets': {
        'web.report_assets_common': [
            'report_html_mobile_fit/static/src/scss/report_html_mobile_fit.scss',
        ],
    },
    'installable': True,
}
