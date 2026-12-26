# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
import re
from datetime import datetime, timezone

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round

from odoo.addons.delivery_ncm import const
from odoo.addons.delivery_ncm.models.ncm_request import NcmError

_logger = logging.getLogger(__name__)

NOT_SENT_STATES = (False, 'cancel_requested', 'cancelled')


def _fit_package_description(items, limit):
    """Join ``items`` ((labels, quantity) pairs, labels the most detailed first) into at most
    ``limit`` characters: detailed names, then short ones, then as many items as fit followed by
    "+N more", and last the first item's name cut short."""
    if not items:
        return ''
    for level in (0, 1):
        text = ', '.join(f"{labels[min(level, len(labels) - 1)]} x{quantity}" for labels, quantity in items)
        if len(text) <= limit:
            return text
    parts = [f"{labels[-1]} x{quantity}" for labels, quantity in items]
    for count in range(len(parts) - 1, 0, -1):
        text = ', '.join(parts[:count]) + f", +{len(parts) - count} more"
        if len(text) <= limit:
            return text
    labels, quantity = items[0]
    tail = f" x{quantity}" + (f", +{len(items) - 1} more" if len(items) > 1 else '')
    room = max(limit - len(tail) - 3, 1)
    name = labels[-1][:room]
    if len(labels[-1]) > room and ' ' in name[room // 2:]:
        name = name[:name.rindex(' ')]  # end on a whole word
    return f"{name.rstrip(' ,;:|-/(')}...{tail}"[:limit]


def normalize_phone(raw):
    """Digits only, without Nepal's +977 prefix; landlines keep their leading 0 (e.g. 015970736)."""
    digits = re.sub(r'\D', '', raw or '')
    if digits.startswith('00'):
        digits = digits[2:]
    if digits.startswith('977') and len(digits) > 10:
        digits = digits[3:]
        if not digits.startswith(('9', '0')):
            digits = '0' + digits
    return digits


def format_amount(value):
    return ('%.2f' % (value or 0.0)).rstrip('0').rstrip('.')


def parse_ncm_datetime(value):
    """'2019-10-18T13:24:30.960365+05:45' -> naive UTC datetime (Odoo's storage format)."""
    if not value:
        return False
    try:
        parsed = datetime.fromisoformat(str(value).strip())
    except ValueError:
        return False
    if parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed.replace(microsecond=0)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    ncm_order_id = fields.Integer(
        string="NCM Order", copy=False, index='btree_not_null',
        help="Order number in the NCM portal.",
    )
    ncm_from_branch_id = fields.Many2one(
        'ncm.branch', string="NCM Pickup Branch", copy=False,
        compute='_compute_ncm_from_branch_id', store=True, readonly=False,
        help="The NCM branch this parcel leaves from: the products' pickup branch, else the warehouse's, "
             "else the delivery method's default.",
    )
    ncm_branch_conflict = fields.Char(
        compute='_compute_ncm_branch_conflict',
        help="Pickup branches of this transfer's products, when there are several.",
    )
    ncm_dest_branch_id = fields.Many2one(
        'ncm.branch', string="NCM Destination Branch", copy=False,
        compute='_compute_ncm_dest_branch_id', store=True, readonly=False,
        help="The NCM branch that delivers to the customer, or where the customer collects the parcel. "
             "Found from the address's NCM delivery area; change it here if it is wrong.",
    )
    ncm_cod_amount = fields.Float(
        string="Cash to Collect", digits='Product Price', copy=False,
        compute='_compute_ncm_cod_amount', store=True, readonly=False,
        help="Cash NCM collects from the customer, delivery charge included (NPR). Computed from what "
             "the customer still owes on the sales order; set 0 when already paid.",
    )
    ncm_instruction = fields.Char(string="Delivery Instruction", copy=False, help="Shown to NCM's rider.")
    ncm_state = fields.Selection(const.NCM_STATES, string="NCM Stage", copy=False, readonly=True, index=True)
    ncm_status = fields.Char(string="NCM Status", copy=False, readonly=True, help="Last status, as NCM words it.")
    ncm_status_date = fields.Datetime(string="NCM Status Since", copy=False, readonly=True)
    ncm_delivery_charge = fields.Float(string="NCM Delivery Charge", copy=False, readonly=True)
    ncm_payment_status = fields.Char(string="NCM Payment Status", copy=False, readonly=True)
    ncm_track_id = fields.Char(string="NCM Track ID", copy=False, readonly=True, help="NCM's tracking code (trackid).")
    ncm_vref = fields.Char(string="NCM Reference", copy=False, readonly=True)
    ncm_package_description = fields.Char(string="NCM Package", copy=False, readonly=True)
    ncm_weight = fields.Float(string="NCM Weight (kg)", copy=False, readonly=True)
    ncm_status_ids = fields.One2many('ncm.order.status', 'picking_id', string="NCM Status History")
    ncm_comment_ids = fields.One2many('ncm.order.comment', 'picking_id', string="NCM Comments")
    ncm_log_checkpoint = fields.Integer(copy=False, help="Technical: last ncm.api.log row already handled.")
    ncm_needs_check = fields.Boolean(compute='_compute_ncm_needs_check')

    @api.depends('carrier_id.delivery_type', 'partner_id.ncm_area_id', 'partner_id.city', 'sale_id')
    def _compute_ncm_dest_branch_id(self):
        for picking in self:
            if picking.carrier_id.delivery_type != 'ncm' or not picking.partner_id:
                picking.ncm_dest_branch_id = False
            elif picking.ncm_state not in NOT_SENT_STATES:
                picking.ncm_dest_branch_id = picking.ncm_dest_branch_id  # Already at NCM: keep.
            elif picking.sale_id:
                picking.ncm_dest_branch_id = picking.sale_id._ncm_get_dest_branch(
                    picking.partner_id, carrier=picking.carrier_id,
                )
            else:
                picking.ncm_dest_branch_id = picking._ncm_customer()._ncm_get_dest_branch()

    def _ncm_move_branches(self):
        """Pickup branches of this transfer's products."""
        self.ensure_one()
        carrier = self.carrier_id
        warehouse = self.picking_type_id.warehouse_id
        return self.env['ncm.branch'].union(*(
            carrier._ncm_pickup_branch_for(move.product_id, warehouse)
            for move in self.move_ids if move.state != 'cancel' and move.product_id
        ))

    @api.depends(
        'carrier_id.delivery_type', 'carrier_id.ncm_from_branch_id', 'move_ids.product_id',
        'move_ids.product_id.ncm_pickup_branch_id', 'picking_type_id.warehouse_id.ncm_pickup_branch_id',
    )
    def _compute_ncm_from_branch_id(self):
        for picking in self:
            if picking.carrier_id.delivery_type != 'ncm':
                picking.ncm_from_branch_id = picking.ncm_from_branch_id
            elif picking.ncm_state not in NOT_SENT_STATES:
                picking.ncm_from_branch_id = picking.ncm_from_branch_id  # Already at NCM: keep.
            else:
                branches = picking._ncm_move_branches()
                if len(branches) <= 1:
                    picking.ncm_from_branch_id = branches or picking.carrier_id.ncm_from_branch_id
                else:
                    picking.ncm_from_branch_id = picking.ncm_from_branch_id  # Mixed: see the warning.

    @api.depends('carrier_id', 'move_ids.product_id', 'move_ids.state')
    def _compute_ncm_branch_conflict(self):
        for picking in self:
            branches = self.env['ncm.branch']
            if picking.carrier_id.delivery_type == 'ncm':
                branches = picking._ncm_move_branches()
            picking.ncm_branch_conflict = ', '.join(branches.mapped('name')) if len(branches) > 1 else False

    @api.depends(
        'carrier_id.delivery_type', 'ncm_from_branch_id', 'move_ids.product_uom_qty', 'move_ids.quantity',
        'move_ids.state', 'sale_id.amount_total', 'sale_id.ncm_rate_breakdown',
        'sale_id.transaction_ids.state', 'sale_id.transaction_ids.amount',
    )
    def _compute_ncm_cod_amount(self):
        npr = self.env.ref('base.NPR')
        for picking in self:
            sale = picking.sale_id
            if picking.ncm_state not in NOT_SENT_STATES:
                picking.ncm_cod_amount = picking.ncm_cod_amount  # Already at NCM: keep.
            elif picking.carrier_id.delivery_type != 'ncm' or not sale or not sale.amount_total:
                picking.ncm_cod_amount = 0.0
            else:
                # What the customer still owes on the order, whatever its total is made of (discounts,
                # gift cards, services...), split over the parcels.
                owed = min(max(sale.amount_total - sale.amount_paid, 0.0), sale.amount_total)
                cod = owed * picking._ncm_order_share()
                if sale.currency_id != npr:
                    cod = sale.currency_id._convert(cod, npr, picking.company_id, fields.Date.today())
                picking.ncm_cod_amount = float_round(cod, precision_digits=2)

    def _ncm_order_share(self):
        """The part of the order's total that this parcel collects (1.0: all of it): what the
        parcel is worth out of all the items and the delivery charge of the order."""
        self.ensure_one()
        lines = self.sale_id.order_line
        order_amount = sum(
            lines.filtered(lambda line: line.is_delivery or line.product_id.type == 'consu').mapped('price_total')
        )
        if self.sale_id.currency_id.is_zero(order_amount):  # Only free items: nothing to split by.
            return 1.0 if self._ncm_is_first_parcel(self._ncm_order_parcels()) else 0.0
        return self._ncm_parcel_amount() / order_amount

    def _ncm_order_parcels(self):
        """The order's NCM parcels. `self` stands for itself, with its unsaved changes when it is
        being edited in a form."""
        self.ensure_one()
        others = self.sale_id.picking_ids.filtered(lambda p: p._origin != self._origin)
        return (others | self).filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel' and p.carrier_id.delivery_type == 'ncm'
        )

    def _ncm_is_first_parcel(self, parcels):
        return self in parcels and self == min(parcels, key=lambda p: p._origin.id or float('inf'))

    def _ncm_parcel_amount(self):
        """What this parcel is worth, in the order's currency: its items, taxes included, plus its
        share of the delivery charge. Not what the customer pays for it: see `_ncm_order_share`."""
        self.ensure_one()
        goods = 0.0
        for move in self.move_ids.filtered(lambda m: m.state != 'cancel' and m.sale_line_id):
            line = move.sale_line_id
            if not line.product_uom_qty:
                continue
            quantity = move.quantity if move.state == 'done' else move.product_uom_qty
            quantity = move.product_uom._compute_quantity(quantity, line.product_uom_id)
            goods += line.price_total / line.product_uom_qty * quantity
        return goods + self._ncm_delivery_share()

    def _ncm_delivery_share(self):
        """This parcel's part of the order's delivery charge: each pickup branch's first parcel
        carries that branch's share, weighted by NCM's quotes for the branches."""
        self.ensure_one()
        sale = self.sale_id
        delivery_total = sum(sale.order_line.filtered('is_delivery').mapped('price_total'))
        if not delivery_total:
            return 0.0
        parcels = self._ncm_order_parcels()
        if not self._ncm_is_first_parcel(
            parcels.filtered(lambda p: p.ncm_from_branch_id == self.ncm_from_branch_id)
        ):
            return 0.0
        breakdown = sale.ncm_rate_breakdown or {}
        # A parcel can still be waiting for its pickup branch: no quote, and an equal share.
        quotes = {branch_id: float(breakdown.get(str(branch_id)) or 0.0)
                  for branch_id in {parcel.ncm_from_branch_id.id for parcel in parcels}}
        if all(quotes.values()):
            return delivery_total * quotes[self.ncm_from_branch_id.id] / sum(quotes.values())
        return delivery_total / len(quotes)

    def _compute_ncm_needs_check(self):
        for picking in self:
            picking.ncm_needs_check = (
                picking.delivery_type == 'ncm'
                and not picking.carrier_tracking_ref
                and picking._ncm_pending_attempt().state == 'uncertain'
            )

    # Sending -------------------------------------------------------------------------------

    def _ncm_pending_attempt(self):
        """The latest order-creation attempt not yet handled by this transfer."""
        self.ensure_one()
        Log = self.env['ncm.api.log'].sudo()
        if not isinstance(self.id, int):
            return Log
        return Log.search([
            ('picking_res_id', '=', self.id),
            ('id', '>', self.ncm_log_checkpoint),
            ('state', 'in', ('created', 'uncertain')),
        ], order='id desc', limit=1)

    def _ncm_customer(self):
        """The person receiving the parcel. For collect-at-branch orders Odoo replaces the
        delivery address with a contact named after the branch; the customer is its parent."""
        self.ensure_one()
        partner = self.partner_id
        if partner.is_pickup_location and partner.parent_id:
            return partner.parent_id
        return partner

    def _ncm_phones(self):
        self.ensure_one()
        partner = self._ncm_customer()
        phones = []
        for raw in (partner.phone, partner.commercial_partner_id.phone):
            phone = normalize_phone(raw)
            if phone and phone not in phones:
                phones.append(phone)
        return (phones + ['', ''])[:2]

    def _ncm_address(self):
        self.ensure_one()
        partner = self._ncm_customer()
        parts = []
        for text in (partner.street, partner.street2, partner.ncm_area_id.name, partner.city):
            # Part by part: a city such as "Lakeside, Kaski" must not repeat the area.
            for part in (text or '').split(','):
                part = part.strip()
                if part and part.lower() not in ', '.join(parts).lower():
                    parts.append(part)
        return ', '.join(parts)

    @staticmethod
    def _ncm_package_labels(product):
        """Names for ``product`` in the package description, the most detailed first.

        Shop names often read "Model | spec | spec": the courier only needs the model, and the
        variant (e.g. its colour) when there is room.
        """
        base = (product.name or '').split('|', 1)[0].strip() or product.display_name
        variant = product.product_template_attribute_value_ids._get_combination_name()
        return [f"{base} ({variant})", base] if variant else [base]

    def _ncm_package_description(self):
        """What the parcel holds, within NCM's limit, e.g. "Redmi 13 Pro+ (Blue) x1, Phone case x2"."""
        self.ensure_one()
        items = [
            (self._ncm_package_labels(move.product_id), format_amount(move.quantity or move.product_uom_qty))
            for move in self.move_ids.filtered(lambda m: m.state != 'cancel' and m.product_id)
        ]
        return _fit_package_description(items, const.PACKAGE_MAX_LENGTH)

    def _ncm_reference(self):
        self.ensure_one()
        sale = self.sale_id
        if not sale:
            return self.name
        others = sale.picking_ids.filtered(lambda p: p != self and p.ncm_order_id)
        return f"{sale.name}-{self.name.rsplit('/', 1)[-1]}" if others else sale.name

    def _ncm_weight_kg(self):
        self.ensure_one()
        weight = self.carrier_id._ncm_to_kg(self.shipping_weight or self.weight)
        return max(1.0, float_round(weight, precision_digits=2))

    def _ncm_prepare_order_values(self):
        self.ensure_one()
        carrier = self.carrier_id
        partner = self._ncm_customer()
        phone, phone2 = self._ncm_phones()
        address = self._ncm_address()
        if self.ncm_branch_conflict:
            raise UserError(_(
                "%(picking)s holds products from several NCM pickup branches (%(branches)s), but an NCM "
                "order leaves from one branch. Move the products of each branch to their own transfer, "
                "or set the products' NCM pickup branch.",
                picking=self.name, branches=self.ncm_branch_conflict,
            ))
        missing = []
        if not self.ncm_from_branch_id:
            missing.append(_("the NCM pickup branch (on the products, or a default on the delivery method)"))
        if not self.ncm_dest_branch_id:
            missing.append(_("the NCM destination branch (set the customer's NCM delivery area)"))
        if not (partner.name or partner.parent_id.name):
            missing.append(_("the customer's name"))
        if not phone:
            missing.append(_("the customer's phone number"))
        if not address:
            missing.append(_("the delivery address"))
        if missing:
            raise UserError(_(
                "Before sending %(picking)s to Nepal Can Move, add %(missing)s.",
                picking=self.name, missing=', '.join(missing),
            ))
        return {
            'name': (partner.name or partner.parent_id.name).strip(),
            'phone': phone,
            'phone2': phone2,
            'cod_charge': format_amount(self.ncm_cod_amount),
            'address': address,
            'fbranch': self.ncm_from_branch_id.name,
            'branch': self.ncm_dest_branch_id.name,
            'package': self._ncm_package_description(),
            'vref_id': self._ncm_reference(),
            'instruction': (self.ncm_instruction or '').strip(),
            'delivery_type': carrier.ncm_delivery_type or 'Door2Door',
            'weight': format_amount(self._ncm_weight_kg()),
        }

    def _ncm_store_sent_values(self, values):
        self.ensure_one()
        try:
            weight = float(values.get('weight') or 0.0)
        except ValueError:
            weight = 0.0
        self.write({
            'ncm_vref': values.get('vref_id'),
            'ncm_package_description': values.get('package'),
            'ncm_weight': weight,
        })

    def _ncm_after_order_created(self, client, order_id, log_id):
        """Record an order NCM holds. Never raises; returns NCM's delivery charge (NPR)."""
        self.ensure_one()
        last_log = self.env['ncm.api.log'].sudo().search([('picking_res_id', '=', self.id)], order='id desc', limit=1)
        self.write({
            'ncm_order_id': order_id,
            'ncm_state': 'created',
            'ncm_status': False,
            'ncm_status_date': fields.Datetime.now(),
            'ncm_delivery_charge': 0.0,
            'ncm_payment_status': False,
            'ncm_track_id': False,
            'ncm_log_checkpoint': max(log_id, last_log.id, self.ncm_log_checkpoint),
        })
        try:
            self._ncm_apply_detail(client.get_order(order_id))
        except NcmError as e:
            _logger.warning("NCM order %s created, but reading it back failed: %s", order_id, e.message)
        if not self.ncm_delivery_charge and self.ncm_from_branch_id and self.ncm_dest_branch_id:
            try:
                self.ncm_delivery_charge = self.carrier_id._ncm_get_rate(self.ncm_from_branch_id, self.ncm_dest_branch_id)
            except (NcmError, UserError):
                pass
        try:
            self._ncm_attach_label()
        except Exception as e:
            if isinstance(e, UserError):  # e.g. wkhtmltopdf missing
                _logger.warning("Could not render the NCM label of %s: %s", self.name, e)
            else:
                _logger.exception("Could not render the NCM label of %s", self.name)
            self.message_post(
                body=_("NCM order %s was created, but its label could not be generated; print it from the transfer.", order_id),
                subtype_xmlid='mail.mt_note',
            )
        return self.ncm_delivery_charge

    def _ncm_attach_label(self):
        self.ensure_one()
        pdf, _content_type = self.env['ir.actions.report']._render_qweb_pdf(
            'delivery_ncm.action_report_ncm_label', self.ids,
        )
        name = f"{self.carrier_id._get_delivery_label_prefix()}-{self.ncm_order_id}.pdf"
        self.message_post(
            body=_("Nepal Can Move label for order %s", self.ncm_order_id),
            attachments=[(name, pdf)],
            subtype_xmlid='mail.mt_note',
        )

    # Status and comments ---------------------------------------------------------------------

    def _ncm_state_for(self, status, vendor_return=False):
        self.ensure_one()
        state = const.status_to_state(status, vendor_return)
        if self.ncm_state == 'cancel_requested' and state not in const.FINAL_STATES:
            return 'cancel_requested'  # Still waiting for NCM to act on our request.
        return state

    def _ncm_set_current_status(self, status, date=None, vendor_return=False):
        """Store NCM's current status. `vendor_return` is NCM's flag for an order on its way
        back to us: its "Delivered" then means returned, and the customer hears nothing."""
        self.ensure_one()
        state = self._ncm_state_for(status, vendor_return)
        changed = state != self.ncm_state
        self.write({'ncm_status': status, 'ncm_state': state, 'ncm_status_date': date or fields.Datetime.now()})
        if changed and state in ('delivered', 'returning', 'returned', 'cancelled', 'exception'):
            if const.status_to_state(status) != const.status_to_state(status, vendor_return):
                # e.g. "Delivered" for a parcel delivered back to us: say what it means.
                stage = dict(self._fields['ncm_state']._description_selection(self.env))[state]
                status = _("%(status)s (%(stage)s)", status=status, stage=stage)
            self.message_post(
                body=_("NCM order %(order)s: %(status)s", order=self.ncm_order_id, status=status),
                subtype_xmlid='mail.mt_note',
            )
        if changed and state in ('out_for_delivery', 'delivered') and self.carrier_id.ncm_notify_customer:
            self._ncm_notify_customer(state)

    def _ncm_notify_customer(self, state):
        """Email the customer that the parcel is on its way, or delivered."""
        self.ensure_one()
        template = self.env.ref(
            'delivery_ncm.mail_template_ncm_out_for_delivery' if state == 'out_for_delivery'
            else 'delivery_ncm.mail_template_ncm_delivered',
            raise_if_not_found=False,
        )
        customer = self.sale_id.partner_id or self._ncm_customer()
        if not template or not customer.email:
            return
        try:
            with self.env.cr.savepoint():
                self.message_post_with_source(
                    template,
                    email_layout_xmlid='mail.mail_notification_light',
                    subtype_xmlid='mail.mt_comment',
                )
        except Exception:  # A mail problem must never break status syncing.
            _logger.exception("Could not email %s about NCM order %s", customer.email, self.ncm_order_id)

    def _ncm_apply_status_history(self, rows):
        """Store NCM's status history (newest first, as NCM sends it). Returns its newest row as
        (date, status, vendor_return), or None."""
        self.ensure_one()
        known = {
            (line.status, line.date)
            for line in self.ncm_status_ids if line.ncm_order_id == self.ncm_order_id
        }
        parsed = []
        for row in rows:
            status = (row.get('status') or '').strip()
            if status:
                date = parse_ncm_datetime(row.get('added_time')) or fields.Datetime.now()
                parsed.append((date, status, const.is_true(row.get('vendor_return'))))
        parsed.sort()
        new_lines = [
            {
                'picking_id': self.id,
                'ncm_order_id': self.ncm_order_id,
                'status': status,
                'ncm_state': const.status_to_state(status, vendor_return),
                'date': date,
            }
            for date, status, vendor_return in parsed if (status, date) not in known
        ]
        if new_lines:
            self.env['ncm.order.status'].sudo().create(new_lines)
        return parsed[-1] if parsed else None

    def _ncm_apply_detail(self, detail, latest=None):
        """Store an NCM order's details and its current status. `latest` is the newest row of
        its status history (see `_ncm_apply_status_history`), when that was read too."""
        self.ensure_one()
        detail = detail if isinstance(detail, dict) else {}
        values = {}
        try:
            if detail.get('delivery_charge') not in (None, ''):
                values['ncm_delivery_charge'] = float(detail['delivery_charge'])
        except (TypeError, ValueError):
            pass
        if detail.get('payment_status'):
            values['ncm_payment_status'] = str(detail['payment_status'])
        if detail.get('trackid'):  # Undocumented, but returned by the order endpoint.
            values['ncm_track_id'] = str(detail['trackid'])
        if values:
            self.write(values)
        # The order's own status wins: its history can lag behind it (demo order 6347 was
        # 'Dispatched' while its newest history row was still 'Pickup Complete').
        status = str(detail.get('last_delivery_status') or '').strip()
        vendor_return = const.is_true(detail.get('vendor_return'))
        date = None  # now
        if latest and (not status or status == latest[1]):
            date, status, vendor_return = latest[0], latest[1], vendor_return or latest[2]
        elif status == self.ncm_status:
            date = self.ncm_status_date
        if not status:
            return
        if (status, date) != (self.ncm_status, self.ncm_status_date) \
                or self._ncm_state_for(status, vendor_return) != self.ncm_state:
            self._ncm_set_current_status(status, date, vendor_return=vendor_return)

    def _ncm_apply_webhook_data(self, data):
        """Keep what a webhook says that NCM's API doesn't: why NCM is returning the parcel."""
        self.ensure_one()
        reason = str(data.get('returnReason') or '').strip()
        if reason:
            self.message_post(
                body=_(
                    "NCM order %(order)s, %(status)s: %(reason)s",
                    order=self.ncm_order_id, status=data.get('status') or data.get('event') or _("return"),
                    reason=reason,
                ),
                subtype_xmlid='mail.mt_note',
            )

    def _ncm_store_comment_rows(self, rows):
        """Store new NCM comments; those from NCM staff also go to the chatter as notes."""
        self.ensure_one()
        Comment = self.env['ncm.order.comment'].sudo()
        root = self.env.ref('base.partner_root')
        for row in sorted(rows, key=lambda r: str(r.get('added_time') or '')):
            body = (row.get('comments') or '').strip()
            if not body:
                continue
            added_time = row.get('added_time') or ''
            key = Comment._make_key(self.ncm_order_id, added_time, body)
            if Comment.search_count([('key', '=', key)]):
                continue
            added_by = (row.get('addedBy') or row.get('added_by') or '').strip()
            Comment.create({
                'picking_id': self.id,
                'ncm_order_id': self.ncm_order_id,
                'body': body,
                'added_by': added_by,
                'date': parse_ncm_datetime(added_time) or fields.Datetime.now(),
                'key': key,
            })
            if added_by.lower() != 'vendor':
                self.message_post(
                    body=Markup("<b>%s</b><br/>%s") % (_("Comment from %s on NCM:", added_by or "NCM"), body),
                    subtype_xmlid='mail.mt_note',
                    author_id=root.id,
                )

    def _ncm_refresh(self, client):
        """Re-read status history, charges and comments of each transfer's NCM order."""
        for picking in self.filtered('ncm_order_id'):
            order_id = picking.ncm_order_id
            latest = picking._ncm_apply_status_history(client.get_order_statuses(order_id))
            picking._ncm_apply_detail(client.get_order(order_id), latest)
            picking._ncm_store_comment_rows(client.get_order_comments(order_id))

    def _ncm_sync_statuses(self, client):
        """Check many orders in bulk calls, then fully refresh only those whose status changed."""
        by_order = {picking.ncm_order_id: picking for picking in self if picking.ncm_order_id}
        order_ids = list(by_order)
        for start in range(0, len(order_ids), const.STATUS_BATCH_SIZE):
            chunk = order_ids[start:start + const.STATUS_BATCH_SIZE]
            try:
                result, errors = client.get_statuses(chunk)
            except NcmError as e:
                _logger.warning("NCM bulk status request failed: %s", e.message)
                return
            if errors:
                _logger.info("NCM does not know these orders: %s", errors)
            for key, status in result.items():
                try:
                    picking = by_order.get(int(key))
                except (TypeError, ValueError):
                    continue
                if not picking or not status or status == picking.ncm_status:
                    continue
                try:
                    picking._ncm_refresh(client)
                except NcmError as e:
                    _logger.warning("Refreshing NCM order %s failed: %s", key, e.message)
                    # Without the order's details there is no `vendor_return` flag: a parcel
                    # already on its way back that now shows "Delivered" has reached us.
                    picking._ncm_set_current_status(status, vendor_return=picking.ncm_state == 'returning')
            self.env['delivery.carrier']._ncm_commit_progress(len(chunk))

    # Buttons -------------------------------------------------------------------------------

    def action_ncm_refresh(self):
        for picking in self.filtered(lambda p: p.delivery_type == 'ncm' and p.ncm_order_id):
            try:
                picking._ncm_refresh(picking.carrier_id._ncm_client())
            except NcmError as e:
                raise UserError(_(
                    "Could not refresh NCM order %(order)s: %(error)s", order=picking.ncm_order_id, error=e.message,
                )) from e
        return True

    def action_ncm_message(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Message NCM"),
            'res_model': 'ncm.comment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }

    def action_ncm_force_create(self):
        """Create a new NCM order although an earlier attempt's outcome is unknown."""
        self.ensure_one()
        picking = self.with_context(ncm_force_create=True)
        if self.state == 'done':
            return picking.send_to_shipper()
        return picking.button_validate()

    def action_ncm_link_order(self):
        """Use an order that already exists at NCM (its number typed into the NCM Order field)."""
        self.ensure_one()
        if not self.ncm_order_id:
            raise UserError(_("Type the NCM order number first."))
        try:
            detail = self.carrier_id._ncm_client().get_order(self.ncm_order_id)
        except NcmError as e:
            raise UserError(_(
                "NCM does not know order %(order)s for this account: %(error)s",
                order=self.ncm_order_id, error=e.message,
            )) from e
        last_log = self.env['ncm.api.log'].sudo().search([('picking_res_id', '=', self.id)], order='id desc', limit=1)
        self.write({'ncm_state': 'created', 'ncm_log_checkpoint': max(last_log.id, self.ncm_log_checkpoint)})
        self._ncm_apply_detail(detail)
        if self.state == 'done' and not self.carrier_tracking_ref:
            return self.send_to_shipper()
        self.message_post(
            body=_("Linked to existing NCM order %s.", self.ncm_order_id), subtype_xmlid='mail.mt_note',
        )
        return True
