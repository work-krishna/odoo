import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

TEMPLATE_XMLID = 'sale.mail_template_sale_confirmation'

# The totals table of the template, as the Sales app stores it (sale/data/mail_template_data.xml):
# "Delivery", "Untaxed Amount", "Taxes" and "Total", with labels written into the email.
STOCK_TOTALS = """\
    <div style="margin: 0px; padding: 0px;" t-if="hasattr(object, 'carrier_id') and object.carrier_id">
        <table width="100%" style="color: #454748; font-size: 12px; border-spacing: 0px 4px; white-space: nowrap;" align="right">
            <tr>
                <td style="width: 60%"/>
                <td style="width: 30%; border-top: 1px solid #dee2e6;" align="right"><span style="font-weight:bold;">Delivery:</span></td>
                <td style="width: 10%; border-top: 1px solid #dee2e6;" align="right" t-out="format_amount(object.amount_delivery, object.currency_id) or ''">$ 0.00</td>
            </tr>
            <tr>
                <td style="width: 60%"/>
                <td style="width: 30%;" align="right"><span style="font-weight:bold;">Untaxed Amount:</span></td>
                <td style="width: 10%;" align="right" t-out="format_amount(object.amount_untaxed, object.currency_id) or ''">$ 10.00</td>
            </tr>
        </table>
    </div>
    <div style="margin: 0px; padding: 0px;" t-else="">
        <table width="100%" style="color: #454748; font-size: 12px; border-spacing: 0px 4px; white-space: nowrap;" align="right">
            <tr>
                <td style="width: 60%"/>
                <td style="width: 30%; border-top: 1px solid #dee2e6;" align="right"><span style="font-weight:bold;">Untaxed Amount:</span></td>
                <td style="width: 10%; border-top: 1px solid #dee2e6;" align="right" t-out="format_amount(object.amount_untaxed, object.currency_id) or ''">$ 10.00</td>
            </tr>
        </table>
    </div>
    <div style="margin: 0px; padding: 0px;">
        <table width="100%" style="color: #454748; font-size: 12px; border-spacing: 0px 4px; white-space: nowrap;" align="right">
            <tr>
                <td style="width: 60%"/>
                <td style="width: 30%;" align="right"><span style="font-weight:bold;">Taxes:</span></td>
                <td style="width: 10%;" align="right" t-out="format_amount(object.amount_tax, object.currency_id) or ''">$ 0.00</td>
            </tr>
            <tr>
                <td style="width: 60%"/>
                <td style="width: 30%; border-top: 1px solid #dee2e6;" align="right"><span style="font-weight:bold;">Total:</span></td>
                <td style="width: 10%; border-top: 1px solid #dee2e6;" align="right" t-out="format_amount(object.amount_total, object.currency_id) or ''">$ 10.00</td>
            </tr>
        </table>
    </div>"""

# The same table listing the lines of the order PDF (account.document_tax_totals_template): each
# subtotal, named after the tax groups' Preceding Subtotal ("Untaxed Amount" when not set), the tax
# of each tax group under it, the cash rounding, then the total. The delivery fee keeps its row.
TAX_TOTALS = """\
    <div style="margin: 0px; padding: 0px;">
        <t t-set="tax_totals" t-value="object.tax_totals or {}"/>
        <t t-set="has_delivery_row" t-value="hasattr(object, 'carrier_id') and object.carrier_id"/>
        <table width="100%" style="color: #454748; font-size: 12px; border-spacing: 0px 4px; white-space: nowrap;" align="right">
            <tr t-if="has_delivery_row">
                <td style="width: 60%"/>
                <td style="width: 30%; border-top: 1px solid #dee2e6;" align="right"><span style="font-weight:bold;">Delivery:</span></td>
                <td style="width: 10%; border-top: 1px solid #dee2e6;" align="right" t-out="format_amount(object.amount_delivery, object.currency_id) or ''">$ 0.00</td>
            </tr>
            <t t-foreach="tax_totals.get('subtotals', [])" t-as="subtotal">
                <t t-set="subtotal_border" t-value="'border-top: 1px solid #dee2e6;' if subtotal_first and not has_delivery_row else ''"/>
                <tr t-if="subtotal['tax_groups']">
                    <td style="width: 60%"/>
                    <td t-attf-style="width: 30%; {{ subtotal_border }}" align="right"><span style="font-weight:bold;"><t t-out="subtotal['name']">Untaxed Amount</t>:</span></td>
                    <td t-attf-style="width: 10%; {{ subtotal_border }}" align="right" t-out="format_amount(subtotal['base_amount_currency'], object.currency_id)">$ 10.00</td>
                </tr>
                <tr t-foreach="subtotal['tax_groups']" t-as="tax_group">
                    <td style="width: 60%"/>
                    <td style="width: 30%;" align="right"><span style="font-weight:bold;"><t t-out="tax_group['group_name']">Tax 15%</t><t t-if="not tax_totals.get('same_tax_base') and tax_group['display_base_amount_currency'] is not False"> on <t t-out="format_amount(tax_group['display_base_amount_currency'], object.currency_id)">$ 10.00</t></t>:</span></td>
                    <td style="width: 10%;" align="right" t-out="format_amount(tax_group['tax_amount_currency'], object.currency_id)">$ 1.50</td>
                </tr>
            </t>
            <tr t-if="'cash_rounding_base_amount_currency' in tax_totals">
                <td style="width: 60%"/>
                <td style="width: 30%;" align="right"><span style="font-weight:bold;">Rounding:</span></td>
                <td style="width: 10%;" align="right" t-out="format_amount(tax_totals['cash_rounding_base_amount_currency'], object.currency_id)">$ 0.00</td>
            </tr>
            <tr>
                <td style="width: 60%"/>
                <td style="width: 30%; border-top: 1px solid #dee2e6;" align="right"><span style="font-weight:bold;">Total:</span></td>
                <td style="width: 10%; border-top: 1px solid #dee2e6;" align="right" t-out="format_amount(object.amount_total, object.currency_id) or ''">$ 10.00</td>
            </tr>
        </table>
    </div>"""


class MailTemplate(models.Model):
    _inherit = 'mail.template'

    @api.model
    def _website_sale_email_tax_totals_apply(self):
        """Put the totals table of the order PDF in the order confirmation email."""
        self._website_sale_email_tax_totals_replace(STOCK_TOTALS, TAX_TOTALS)

    @api.model
    def _website_sale_email_tax_totals_restore(self):
        """Put back the original totals table of the order confirmation email."""
        self._website_sale_email_tax_totals_replace(TAX_TOTALS, STOCK_TOTALS)

    @api.model
    def _website_sale_email_tax_totals_replace(self, old, new):
        """Replace the totals table `old` by `new` in every language of the body of the order
        confirmation template. A body that has neither (edited by hand) is left alone."""
        template = self.env.ref(TEMPLATE_XMLID, raise_if_not_found=False)
        if not template:
            return
        self.env.cr.execute("SELECT body_html FROM mail_template WHERE id = %s", [template.id])
        bodies = self.env.cr.fetchone()[0] or {}
        installed_langs = {code for code, _name in self.env['res.lang'].get_installed()} | {'en_US'}
        changed = {}
        for lang, body in bodies.items():
            if not body or lang not in installed_langs or new in body:
                continue
            if body.count(old) != 1:
                _logger.warning(
                    "Order confirmation email (%s): the totals table of the %s body was edited by hand and is"
                    " left as it is.", TEMPLATE_XMLID, lang,
                )
                continue
            changed[lang] = body.replace(old, new)
        if changed:
            template.sudo().update_field_translations('body_html', changed)
            _logger.info("Order confirmation email (%s): totals table replaced in %s.", TEMPLATE_XMLID, ', '.join(changed))
