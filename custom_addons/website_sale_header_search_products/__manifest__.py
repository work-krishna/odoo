{
    'name': 'eCommerce: Header Search Finds Products Only',
    'version': '19.0.1.0.0',
    'summary': "The website header's search suggests and finds products only, not pages",
    'description': """
The search field of the website header searches everything: pages (such as
"Contact us"), blog posts, products... and its results page lists them all.

With this module it searches products only, like the shop's own search: the
suggestions shown while typing are products, and Enter (or its button) opens
the shop with the matching products, where the shop's filters and sorting
apply.

Same on computers and phones, whatever the header.
""",
    'category': 'Website/Website',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['website_sale'],
    'data': [
        'views/templates.xml',
    ],
    'installable': True,
}
