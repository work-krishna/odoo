# Part of Odoo. See LICENSE file for full copyright and licensing details.
"""Order status and cancellation for the shop's Android and iOS apps (JSON-RPC, signed-in
customer). See the README for the payloads."""

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request

APP_CHANNELS = ('android', 'ios')
MAX_PAGE = 100


class OrderConfirmationAppController(http.Controller):

    def _app_order(self, order_id):
        """The signed-in customer's order (sudo), or MissingError."""
        order = request.env['sale.order'].browse(int(order_id)).exists()
        if not order:
            raise MissingError(request.env._("This order does not exist."))
        try:
            order.check_access('read')
        except AccessError:
            raise MissingError(request.env._("This order does not exist."))
        return order.sudo()

    def _app_order_values(self, order, details=False):
        tracking = order._customer_tracking_values()
        values = {
            'id': order.id,
            'name': order.name,
            'date': fields.Datetime.to_string(order.placed_date or order.date_order),
            'amount_total': order.amount_total,
            'currency': order.currency_id.name,
            'state': tracking['state'],
            'status': tracking['status'],
            'can_cancel': order._customer_can_cancel(),
            'url': order.get_portal_url(),
        }
        if details:
            values.update({
                'notice': tracking['notice'],
                'parcels': tracking['parcels'],
                'cancel_reasons': [{
                    'id': reason.id,
                    'name': reason.name,
                    'requires_note': reason.requires_note,
                } for reason in order._customer_cancel_reasons()] if values['can_cancel'] else [],
            })
        return values

    @http.route('/customer_app/v1/orders', type='jsonrpc', auth='user', methods=['POST'])
    def customer_app_orders(self, limit=20, offset=0, **kwargs):
        """The customer's orders, newest first, each with its current status."""
        partner = request.env.user.partner_id
        domain = [
            ('partner_id', 'child_of', [partner.commercial_partner_id.id]),
            '|', ('state', '=', 'sale'), ('placed_date', '!=', False),
        ]
        try:
            limit = max(1, min(int(limit), MAX_PAGE))
            offset = max(0, int(offset))
        except (TypeError, ValueError):
            limit, offset = 20, 0
        SaleOrder = request.env['sale.order']
        orders = SaleOrder.search(domain, limit=limit, offset=offset, order='date_order desc, id desc')
        return {
            'orders': [self._app_order_values(order.sudo()) for order in orders],
            'total': SaleOrder.search_count(domain),
        }

    @http.route('/customer_app/v1/orders/<int:order_id>', type='jsonrpc', auth='user', methods=['POST'])
    def customer_app_order(self, order_id, **kwargs):
        """One order: its status, each parcel's steps, and whether (and why) it can be cancelled."""
        return self._app_order_values(self._app_order(order_id), details=True)

    @http.route('/customer_app/v1/orders/<int:order_id>/cancel', type='jsonrpc', auth='user', methods=['POST'])
    def customer_app_order_cancel(self, order_id, platform, reason_id, note=None, **kwargs):
        """Cancel the order from the app. `platform` is 'android' or 'ios'; `reason_id` one of
        the order's `cancel_reasons`."""
        if platform not in APP_CHANNELS:
            raise ValidationError(request.env._("Platform must be 'android' or 'ios'."))
        order = self._app_order(order_id)
        reason = request.env['sale.order.cancel.reason'].sudo().browse(
            int(reason_id) if str(reason_id).isdigit() else 0
        ).exists()
        if not reason or reason.kind != 'customer':
            raise ValidationError(request.env._("Pick one of the offered reasons."))
        if note is not None and not isinstance(note, str):
            raise ValidationError(request.env._("The note must be text."))
        order._customer_cancel(platform, customer_reason=reason, note=note)
        return self._app_order_values(order, details=True)
