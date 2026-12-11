# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _get_frontend_writable_fields(self):
        """Customers no longer choose how invoices reach them: always by email, as a PDF.
        ("by Post" would spend paid postal credits; the electronic formats are European
        e-invoicing standards.)"""
        return super()._get_frontend_writable_fields() - {'invoice_sending_method', 'invoice_edi_format'}
