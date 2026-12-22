{
    'name': 'Website: Search Field in the Phone Header',
    'version': '19.0.1.0.0',
    'summary': 'On phones, the search field is in the header bar instead of inside the menu',
    'description': """
On phones and small tablets, the website header only shows the logo, the
icons (cart, wishlist) and the menu button: the search field is inside the
menu, so searching takes a tap to open the menu first.

With this module, the search field is in the header bar, in the room between
the logo and the icons. It is moved, not copied: the menu no longer has one.

The field searches like the menu's did (Enter or its button opens the
results), it has the same look, and the "Search Bar" option of the header in
the website editor still shows or hides it. It never pushes the icons out of
the bar: when the cart or the wishlist appears, the field gets narrower. The
suggestions shown while typing span the bar, from the logo to the menu
button, rather than the narrow field, and each shows its picture on the left
with the name, the category and the price one under the other next to it.
Computers keep their header, and its suggestions, as they are.
""",
    'category': 'Website/Website',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['website'],
    'data': [
        'views/templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_header_mobile_search/static/src/scss/header_mobile_search.scss',
            'website_header_mobile_search/static/src/interactions/search_bar_results.js',
        ],
        'web.assets_tests': [
            'website_header_mobile_search/static/tests/tours/**/*',
        ],
    },
    'installable': True,
}
