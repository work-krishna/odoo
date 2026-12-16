# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.delivery_ncm import const
from odoo.addons.delivery_ncm.models.ncm_request import NcmError
from odoo.addons.delivery_ncm.models.stock_picking import normalize_phone


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    ncm_rate_breakdown = fields.Json(
        copy=False,
        help="Technical: NCM's quote (NPR) per pickup branch id, used to split the delivery charge "
             "between the order's parcels.",
    )
    # The customer's delivery record at NCM, checked in the background once the order is placed.
    ncm_record_id = fields.Many2one('ncm.customer.record', string="NCM Record", copy=False, readonly=True)
    ncm_record_state = fields.Selection(
        [('done', "Checked"), ('no_phone', "No phone number"), ('failed', "Check failed")],
        copy=False, readonly=True,
    )
    ncm_record_checked_date = fields.Datetime(copy=False, readonly=True)
    ncm_record_error = fields.Char(copy=False, readonly=True)
    ncm_record_risk = fields.Selection(related='ncm_record_id.risk', string="NCM Returns")
    ncm_record_returned = fields.Integer(related='ncm_record_id.total_returned', string="NCM Returned")
    ncm_record_current = fields.Boolean(
        compute='_compute_ncm_record_summary',
        help="Technical: the stored record is for the phone number the order has now.",
    )
    ncm_record_summary = fields.Char(string="NCM Delivery Record", compute='_compute_ncm_record_summary')

    @api.depends(
        'ncm_record_id', 'ncm_record_state', 'ncm_record_error',
        'partner_id.phone', 'partner_shipping_id.phone', 'partner_shipping_id.parent_id.phone',
    )
    def _compute_ncm_record_summary(self):
        for order in self:
            phone = order._ncm_record_phone()
            record = order.ncm_record_id
            order.ncm_record_current = bool(record and record.phone == phone)
            if not phone:
                summary = _("No phone number on the customer")
            elif order.ncm_record_current:
                summary = _("%(summary)s (phone %(phone)s)", summary=record.summary, phone=phone)
                if record.environment == 'demo':
                    summary += _(" · NCM test environment, not real data")
            elif order.ncm_record_state == 'failed':
                summary = _("Could not ask NCM: %s", order.ncm_record_error or '')
            elif record:
                summary = _("Phone number changed: check again")
            else:
                summary = _("Not checked yet")
            order.ncm_record_summary = summary

    def _ncm_record_phone(self):
        """The phone number NCM knows the customer by: the delivery contact's, as NCM orders use."""
        self.ensure_one()
        partner = self.partner_shipping_id or self.partner_id
        if partner.is_pickup_location and partner.parent_id:
            partner = partner.parent_id  # The pickup-point contact Odoo creates at confirmation.
        for raw in (partner.phone, partner.commercial_partner_id.phone, self.partner_id.phone):
            phone = normalize_phone(raw)
            if phone:
                return phone
        return ''

    def _ncm_record_carrier(self):
        """The NCM delivery method whose account answers the check: the order's own, else any
        NCM method with a token, production first."""
        self.ensure_one()
        carrier = self.carrier_id.sudo()
        if carrier.delivery_type == 'ncm' and carrier.ncm_api_token:
            return carrier
        carriers = self.env['delivery.carrier'].sudo().search([
            ('delivery_type', '=', 'ncm'), ('ncm_api_token', '!=', False),
            ('company_id', 'in', [False, self.company_id.id]),
        ])
        return carriers.sorted(lambda c: (not c.prod_environment, c.sequence, c.id))[:1]

    def action_ncm_check_customer_record(self):
        self._ncm_check_customer_record(force=True)

    def _ncm_check_customer_record(self, force=False):
        """Store the customer's NCM delivery record on each order. `force` asks NCM even when a
        recent answer for the same phone number is stored."""
        Record = self.env['ncm.customer.record'].sudo()
        now = fields.Datetime.now()
        reuse_after = now - timedelta(hours=const.CUSTOMER_RECORD_REUSE_HOURS)
        for order in self:
            values = {'ncm_record_checked_date': now, 'ncm_record_error': False}
            phone = order._ncm_record_phone()
            carrier = order._ncm_record_carrier() if phone else None
            if not phone:
                values.update(ncm_record_state='no_phone', ncm_record_id=False)
            elif not carrier:
                values.update(
                    ncm_record_state='failed',
                    ncm_record_error=_("no Nepal Can Move delivery method has an API token"),
                )
            else:
                environment = carrier._ncm_environment()
                record = Record.search([('phone', '=', phone), ('environment', '=', environment)], limit=1)
                try:
                    if force or not record or not record.checked_date or record.checked_date < reuse_after:
                        record = Record._ncm_fetch(carrier._ncm_client(), environment, phone)
                    values.update(ncm_record_state='done', ncm_record_id=record.id)
                except (NcmError, UserError) as e:
                    values.update(ncm_record_state='failed', ncm_record_error=str(e)[:250])
            order.sudo().write(values)

    @api.model
    def _ncm_cron_check_customer_records(self):
        """Check the customers of newly placed orders, and retry failed checks for a while."""
        now = fields.Datetime.now()
        orders = self.sudo().search([
            ('state', 'in', ('sent', 'sale')),
            ('create_date', '>=', now - timedelta(days=const.CUSTOMER_RECORD_CHECK_DAYS)),
            '|',
            ('ncm_record_state', '=', False),
            '&', '&',
            ('ncm_record_state', '=', 'failed'),
            ('ncm_record_checked_date', '<', now - timedelta(hours=1)),
            ('create_date', '>=', now - timedelta(hours=const.CUSTOMER_RECORD_RETRY_HOURS)),
        ], order='id', limit=200)
        for order in orders:
            order._ncm_check_customer_record()
            self.env['delivery.carrier']._ncm_commit_progress(1)

    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') in ('sent', 'sale'):
            # Placed (quotation sent or order confirmed): look the customer up at NCM, a minute later
            # so that the order confirmation email is sent first (see CUSTOMER_RECORD_CHECK_DELAY_MINUTES).
            cron = self.env.ref('delivery_ncm.ir_cron_ncm_check_customer_records', raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger(
                    fields.Datetime.now() + timedelta(minutes=const.CUSTOMER_RECORD_CHECK_DELAY_MINUTES)
                )
        return res

    def set_delivery_line(self, carrier, amount):
        res = super().set_delivery_line(carrier, amount)
        self._ncm_store_rate_breakdown(carrier)
        return res

    def _ncm_store_rate_breakdown(self, carrier):
        """Remember each parcel's quote. Right after a quote, NCM's answers are still cached."""
        for order in self:
            breakdown = False
            if carrier.delivery_type == 'ncm':
                try:
                    breakdown = {str(branch.id): charge for branch, charge in carrier._ncm_rate_groups(order)}
                except (UserError, NcmError):
                    breakdown = False
            order.ncm_rate_breakdown = breakdown

    def _ncm_pickup_branch(self, carrier=None):
        """The NCM branch chosen as pickup point, if `carrier` is the order's collect-at-branch
        method and a branch was chosen."""
        self.ensure_one()
        carrier = carrier or self.carrier_id
        location = self.pickup_location_data or {}
        if carrier != self.carrier_id or not carrier.ncm_use_locations or not location.get('id'):
            return self.env['ncm.branch']
        try:
            return self.env['ncm.branch'].sudo().browse(int(location['id'])).exists()
        except (TypeError, ValueError):
            return self.env['ncm.branch']

    def _ncm_get_dest_branch(self, partner=None, carrier=None):
        """The NCM branch this order ships to: the chosen pickup branch for collect-at-branch
        methods, otherwise the branch serving the delivery address."""
        self.ensure_one()
        branch = self._ncm_pickup_branch(carrier)
        if branch:
            return branch
        partner = partner or self.partner_shipping_id
        if partner.is_pickup_location and partner.parent_id:
            partner = partner.parent_id  # The pickup-point contact Odoo creates at confirmation.
        return partner._ncm_get_dest_branch() if partner else self.env['ncm.branch']

    def _get_pickup_locations(self, zip_code=None, country=None, **kwargs):
        """NCM branches to collect from. The selector's search box is sent as `zip_code`: a town,
        district or area name is searched; a postal code falls back to the delivery address."""
        if self.carrier_id.delivery_type != 'ncm':
            return super()._get_pickup_locations(zip_code=zip_code, country=country, **kwargs)
        self.ensure_one()
        locations = self.carrier_id._ncm_get_close_locations(self.partner_shipping_id, search=zip_code)
        if not locations:
            return {'error': _("No NCM branch found. Type a town or district, e.g. Pokhara.")}
        return {'pickup_locations': locations}

    def _set_pickup_location(self, pickup_location_data):
        """Re-price once the customer picks a branch: NCM's charge depends on the branch."""
        super()._set_pickup_location(pickup_location_data)
        carrier = self.carrier_id
        if carrier.delivery_type != 'ncm' or not self.pickup_location_data:
            return
        rate = carrier.rate_shipment(self)
        if rate.get('success'):
            location = self.pickup_location_data
            self.set_delivery_line(carrier, rate['price'])  # website_sale resets the location here...
            self.pickup_location_data = location           # ...so put it back,
            self._ncm_store_rate_breakdown(carrier)        # and quote parcels to that branch again.

    def _ncm_set_pickup_branch(self, branch):
        """Choose `branch` as this order's pickup point (used by tests and scripts)."""
        self.ensure_one()
        self._set_pickup_location(json.dumps(branch._ncm_pickup_location_values()))
