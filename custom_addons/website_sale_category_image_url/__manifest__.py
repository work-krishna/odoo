{
    'name': 'Shop: Cached Category Pictures',
    'version': '19.0.1.0.0',
    'summary': 'Link the category pictures at the top of the shop instead of writing them into the page, so the browser keeps them',
    'description': """
The categories shown at the top of the shop (Website > Editor > Shop >
Categories: Top) have their pictures written inside the page itself, as text.
A browser can't keep those apart from the page, so they are downloaded again at
every visit and every refresh. With a few large pictures the page weighs close
to 1 MB, and the products only show once the pictures before them have arrived.

With this module the page only links to each picture. The browser downloads it
once and keeps it, until the picture of the category changes.

The shop looks the same, with every style of the categories.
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
