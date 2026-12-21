# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request

from odoo.addons.sale.controllers.portal import CustomerPortal


class OrderConfirmationPortal(CustomerPortal):

    # Placed orders are the customer's orders, even before staff confirm them; and cancelled
    # ones stay there, with the reason.
    def _prepare_orders_domain(self, partner):
        return [
            ('partner_id', 'child_of', [partner.commercial_partner_id.id]),
            '|', ('state', '=', 'sale'), ('placed_date', '!=', False),
        ]

    def _prepare_quotations_domain(self, partner):
        return super()._prepare_quotations_domain(partner) + [('placed_date', '=', False)]

    @http.route('/my/orders/<int:order_id>/cancel', type='http', auth='public', website=True,
                methods=['POST'], csrf=True)
    def portal_order_cancel(self, order_id, access_token=None, reason_id=None, note=None, **kwargs):
        try:
            order_sudo = self._document_check_access('sale.order', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        reason = request.env['sale.order.cancel.reason'].sudo().browse(
            int(reason_id) if (reason_id or '').isdigit() else 0
        ).exists()
        if not reason or reason.kind != 'customer':
            error = 'reason'
        elif reason.requires_note and not (note or '').strip():
            error = 'note'
        else:
            error = None
            try:
                order_sudo._customer_cancel('website', customer_reason=reason, note=note)
            except UserError:
                error = 'closed'
        if error:
            return request.redirect(order_sudo.get_portal_url(query_string=f'&cancel_error={error}', anchor='order_tracking'))
        return request.redirect(order_sudo.get_portal_url(anchor='order_tracking'))
