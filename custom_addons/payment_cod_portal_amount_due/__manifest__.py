{
    'name': 'Cash on Delivery: Amount Due on the Customer Portal',
    'version': '19.0.1.0.0',
    'summary': 'On an invoice or order page, a Cash on Delivery payment box shows the amount '
               'still due, and "Communication" is called "Reference Number"',
    'description': """
A Cash on Delivery payment stays "pending" in Odoo, also after the invoice has
been paid. So the customer's invoice page could say "Paid" at the top and,
just below, "Finalize your payment: The delivery staff will collect payment
upon delivery."

With this module, on the invoice and sales order pages of the customer portal,
the Cash on Delivery box shows the amount due instead of that message:

- invoice page: what is left to pay on the invoice;
- order page: the order total, less what has been paid on its invoices or
  online (whichever is more);
- "Finalize your payment" is only shown while something is due.

Other places keep the provider's message: the payment status page after
checkout, and other providers (wire transfer instructions, etc.).

The order number given with a payment was called "Communication", while the
emails call it a reference. It is now called "Reference Number" in the
payment box, on the shop's order confirmation page and after paying an
invoice.
""",
    'category': 'Accounting/Payment Providers',
    'author': 'EMI Platform',
    'license': 'LGPL-3',
    'depends': ['delivery', 'account_payment', 'website_sale'],
    'data': [
        'views/payment_templates.xml',
        'views/account_portal_templates.xml',
        'views/website_sale_templates.xml',
    ],
    'installable': True,
}
