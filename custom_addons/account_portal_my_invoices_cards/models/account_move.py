from odoo import _, fields, models

from odoo.addons.sale_portal_my_orders_cards.models.sale_order import (
    CARD_PRODUCTS,
    first_line,
    format_quantity,
    product_image_url,
)

SUCCESS, INFO, WARNING, DANGER, PRIMARY, MUTED = (
    'text-bg-success', 'text-bg-info', 'text-bg-warning', 'text-bg-danger', 'text-bg-primary', 'text-bg-secondary',
)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _my_invoices_is_overdue(self):
        self.ensure_one()
        return bool(
            self.move_type in ('out_invoice', 'out_receipt')
            and self.state == 'posted'
            and self.payment_state in ('not_paid', 'partial')
            and self.invoice_date_due
            and self.invoice_date_due < fields.Date.context_today(self)
        )

    def _my_invoices_status(self):
        """The invoice's status as the customer reads it: (label, badge class)."""
        self.ensure_one()
        if self.state == 'cancel':
            return _("Cancelled"), MUTED
        if self.state == 'draft':
            return _("Draft"), MUTED
        if self.payment_state == 'reversed':
            return _("Reversed"), MUTED
        settled = self.currency_id.is_zero(self.amount_residual)
        if self.move_type in ('out_refund', 'in_refund'):
            if settled:
                return _("Refunded"), SUCCESS
            if self.payment_state == 'partial':
                return _("Partly refunded"), WARNING
            return _("Refund pending"), INFO
        if settled:
            return _("Paid"), SUCCESS
        if self.payment_state == 'in_payment':
            return _("Processing payment"), INFO
        tx = self.get_portal_last_transaction()
        if tx.state == 'authorized':
            return _("Authorized"), PRIMARY
        if tx.state == 'pending' and tx.provider_code not in ('none', 'custom'):
            return _("Payment pending"), WARNING
        # Cash on delivery: the invoice is due on the day it's made, but the customer pays the
        # courier. "Overdue" would only alarm them.
        if tx.state == 'pending' and tx.provider_id.custom_mode == 'cash_on_delivery':
            return _("Cash on delivery"), INFO
        if self._my_invoices_is_overdue():
            return _("Overdue"), DANGER
        if self.payment_state == 'partial':
            return _("Partly paid"), WARNING
        return _("Waiting for payment"), INFO

    def _my_invoices_card_values(self):
        """What the invoice's card in My Invoices shows."""
        self.ensure_one()
        lines = self.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        # Delivery charges, discounts and down payments close the list, so the amounts add up.
        others = lines.filtered(lambda line: line._my_invoices_is_other())
        products = lines - others
        label, badge = self._my_invoices_status()
        return {
            'refund': self.move_type in ('out_refund', 'in_refund'),
            'status': label,
            'badge': badge,
            'overdue': self._my_invoices_is_overdue(),
            'to_pay': not self.currency_id.is_zero(self.amount_residual) and self.payment_state != 'reversed',
            'products': products[:CARD_PRODUCTS],
            'more': len(products) - CARD_PRODUCTS if len(products) > CARD_PRODUCTS else 0,
            'others': others,
            'orders': self.line_ids.sale_line_ids.order_id,
        }


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _my_invoices_is_other(self):
        """A delivery charge, a discount or a down payment, rather than something bought."""
        self.ensure_one()
        return any(
            line._is_delivery() or line.is_downpayment or ('is_reward_line' in line._fields and line.is_reward_line)
            for line in self.sale_line_ids
        )

    def _my_invoices_is_delivery(self):
        self.ensure_one()
        return any(line._is_delivery() for line in self.sale_line_ids)

    def _my_invoices_name(self):
        self.ensure_one()
        if self.product_id and not self._my_invoices_is_other():
            return self.product_id.with_context(display_default_code=False).display_name
        return first_line(self.name or self.product_id.display_name)

    def _my_invoices_image_url(self):
        self.ensure_one()
        return product_image_url(self.product_id)

    def _my_invoices_quantity(self):
        self.ensure_one()
        return format_quantity(self.env, self.quantity, self.product_uom_id)

    def _my_invoices_unit_price(self):
        """The price of one, VAT included (after any discount), like the amount."""
        self.ensure_one()
        if not self.quantity:
            return self.price_total
        return self.currency_id.round(self.price_total / self.quantity)
