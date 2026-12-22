{
    'name': 'Invoicing: Order Number Shown Once',
    'version': '19.0.1.0.0',
    'summary': 'The invoice shows the order number once, not as both "Source" and "Reference", '
               'and drops "Payment Communication" once the invoice is paid',
    'description': """
An invoice made from a sales order printed the order number up to three times:

- **Source**: the document the invoice was made from (the sales order);
- **Reference**: the customer's own reference for the order. When the
  customer gave none, which is the case for every website order, Odoo puts
  the order number there too;
- **Payment Communication**: what to write on a bank transfer.

With this module, on the PDF and on the invoice's web view in the customer
portal:

- "Source" is left out when it is the same as "Reference". It is still shown
  when the customer gave a reference of their own (e.g. a purchase order
  number), since the two then differ.
- "Payment Communication" is left out once the invoice is paid, since there
  is nothing left to transfer.
""",
    'category': 'Accounting/Accounting',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'views/report_invoice.xml',
    ],
    'installable': True,
}
