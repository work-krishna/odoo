# Email Invoices Automatically

When a customer invoice or credit note is confirmed, Odoo emails it to the customer. It doesn't matter who confirms it: staff, Odoo's automatic invoice after an online payment, POS, or a scheduled posting.

- The email uses the standard invoice email template, and the PDF is laid out with the company's *Document Layout*.
- Invoices are always sent by email, even when the contact's "Invoice sending" is set to Manual or by Post.
- The email goes out through Odoo's background job "Send Invoices automatically", usually within a minute. Confirming an invoice therefore stays fast. If the email fails, the job retries and logs the problem on the invoice.
- An invoice is emailed once. Confirming it again after a reset to draft doesn't resend it. Neither does a background job that finds the invoice already sent another way (Odoo's automatic invoice email, or *Send* clicked by hand).
- Skipped: vendor bills, and customers without an email address.

The staff member who confirmed the invoice gets the usual "Invoices sent" notification. Invoices confirmed by the website are sent as OdooBot.
