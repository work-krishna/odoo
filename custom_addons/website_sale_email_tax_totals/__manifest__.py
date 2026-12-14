{
    'name': 'Shop: Order Email Totals Like the Order PDF',
    'version': '19.0.1.0.0',
    'summary': 'The order confirmation email lists the same subtotal and tax lines as the order PDF (e.g. "Taxable Amount" and "VAT 13%") instead of "Untaxed Amount" and "Taxes"',
    'description': """
The order confirmation email of the shop (Sales: Order Confirmation, also
sent as "Pending Order") ends with a totals table whose labels are written
into the email: "Untaxed Amount" and "Taxes". The order PDF, the customer
portal and the invoices name these lines after the tax groups instead: the
subtotal is the tax group's Preceding Subtotal (e.g. "Taxable Amount",
Invoicing > Configuration > Accounting > Tax Groups, in developer mode) and
each tax is the tax group's name (e.g. "VAT 13%").

With this module, the email lists the same lines as the PDF: the delivery
fee (as before), each subtotal and the tax of each tax group, then the
total. An order without tax shows the total alone, as in the PDF.

The table is only in the email of orders placed on the website (the email
of an order confirmed in the backend has no product table).

The template is stored in the database (it is not updated with the Sales
app), so the module changes the totals table of the stored template when it
is installed or upgraded, and puts the original table back when it is
uninstalled. A template whose totals table was edited by hand is left
alone, with a warning in the log. Resetting the template (Reset Template,
in developer mode) brings back the original table: upgrade the module to
change it again.
""",
    'category': 'Website/Website',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['website_sale'],
    'data': [
        'data/mail_template_data.xml',
    ],
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
