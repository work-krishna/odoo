{
    'name': 'Invoicing: My Invoices as Cards',
    'version': '19.0.1.0.0',
    'summary': 'My Invoices shows each invoice as a card like My Orders: number, dates, status '
               'and total, then each product with its picture, unit price x quantity = amount',
    'description': """
The customer portal's invoice list (/my/invoices, with its filters such as
Overdue invoices) shows each invoice or credit note as a card, in the layout
of My Orders (sale_portal_my_orders_cards)::

    INV/2083-84/0002  Invoiced 22 Dec 2026  Due 22 Dec 2026   [Overdue]   10,089.00 Rs
    [pic] HUAWEI Band 11 ...            9,990.00 Rs x Qty: 1  =  9,990.00 Rs
    [truck] Home delivery (Nepal Can Move)                          99.00 Rs
    Order S00002                                                  [Pay now]

- The header has the number, the invoice date, the due date while something
  is left to pay (red once it's past), what is left to pay on a partly paid
  invoice, the next installment if the payment terms have several, the status
  and the total.
- Status: Paid, Partly paid, Waiting for payment, Overdue, Cash on delivery
  (unpaid, with a cash-on-delivery payment waiting for the courier: not called
  overdue), Payment pending / Authorized (online payment under way),
  Processing payment, Reversed; credit notes: Refund pending, Partly refunded,
  Refunded.
- Then the first 3 products, "+ N more items", then delivery charges,
  discounts and down payments, so the amounts add up to the total. Amounts
  include VAT.
- The footer links the sales order(s) and has Pay now when the invoice can be
  paid online (as the table had).
- The whole card opens the invoice. On phones it stacks like My Orders.

Which invoices are listed doesn't change (Odoo leaves out drafts and
cancelled invoices).
""",
    'category': 'Accounting/Accounting',
    'author': 'Krishna Kumar Sah',
    'license': 'LGPL-3',
    'depends': ['account_payment', 'sale_portal_my_orders_cards'],
    'data': [
        'views/account_portal_templates.xml',
    ],
    'installable': True,
}
