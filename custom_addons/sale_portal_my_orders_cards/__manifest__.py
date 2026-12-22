{
    'name': 'Sales: My Orders as Cards',
    'version': '19.0.1.0.0',
    'summary': 'My Orders shows each order as a card: reference, date, status and total, then '
               'each product with its picture, unit price x quantity = amount',
    'description': """
The customer portal's My Orders page (/my/orders) lists each order as a card
instead of a table row::

    S00008   Ordered 14 Dec 2026                  [Packed]   Rs 177,587
    [pic] Huawei Freebuds 7i         Rs 17,490 x Qty: 1  =  Rs 17,490
    [pic] HONOR X6d 5G               Rs 29,999 x Qty: 1  =  Rs 29,999
    [pic] HONOR 600 Pro 5G          Rs 129,999 x Qty: 1  = Rs 129,999
    [truck] Home delivery (Nepal Can Move)                     Rs 99

- The header has the reference, the date the customer ordered, the status
  (from Order Confirmation by Phone: Waiting for confirmation, Packed, Out for
  delivery, Delivered, Returned, Cancelled...) and the order total.
- Then the first 3 products, with "+ N more items" below them, then the
  delivery charge and any discount, so the amounts add up to the total.
  Amounts include VAT, like the total.
- The whole card opens the order.
- On phones the header takes two lines (reference and status, then date and
  total), and each product puts "unit price x Qty = amount" under its name.
- Pictures show for unpublished or archived products too (signed links that
  only open that picture).

Which orders are listed (cancelled and returned ones included) is decided by
Order Confirmation by Phone.
""",
    'category': 'Sales/Sales',
    'author': 'Krishna Kumar Sah',
    'license': 'LGPL-3',
    'depends': ['sale_order_confirmation'],
    'data': [
        'views/sale_portal_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'sale_portal_my_orders_cards/static/src/scss/my_orders_cards.scss',
        ],
    },
    'installable': True,
}
