# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models

from odoo.addons.delivery_ncm import const
from odoo.addons.delivery_ncm.models.stock_picking import parse_ncm_datetime


def _count(value):
    try:
        return max(int(value or 0), 0)
    except (TypeError, ValueError):
        return 0


class NcmCustomerRecord(models.Model):
    """What NCM knows about a phone number across all its vendors: how many orders that customer
    received, and how many came back. One row per phone number and NCM environment."""
    _name = 'ncm.customer.record'
    _description = "NCM customer delivery record"
    _order = 'checked_date desc, id desc'
    _rec_name = 'phone'

    phone = fields.Char(required=True, index=True, readonly=True)
    environment = fields.Selection(
        [('demo', "Test environment"), ('production', "Production")],
        required=True, readonly=True,
    )
    total_orders = fields.Integer(readonly=True)
    total_delivered = fields.Integer(readonly=True)
    total_returned = fields.Integer(readonly=True)
    in_progress = fields.Integer(compute='_compute_figures')
    return_rate = fields.Float(
        compute='_compute_figures', help="Returned parcels as a share of the customer's finished orders.",
    )
    risk = fields.Selection(const.CUSTOMER_RECORD_RISKS, compute='_compute_risk', store=True)
    summary = fields.Char(compute='_compute_figures')
    ncm_last_update = fields.Datetime(string="Updated at NCM", readonly=True)
    checked_date = fields.Datetime(string="Checked On", readonly=True)

    _phone_environment_uniq = models.Constraint(
        'UNIQUE(phone, environment)', "NCM's record for this phone number is already stored.",
    )

    @api.depends('total_orders', 'total_delivered', 'total_returned')
    def _compute_figures(self):
        for record in self:
            finished = record.total_delivered + record.total_returned
            record.in_progress = max(record.total_orders - finished, 0)
            record.return_rate = record.total_returned / finished if finished else 0.0
            if not record.total_orders:
                record.summary = _("No NCM delivery history")
                continue
            parts = [_("%(delivered)s delivered", delivered=record.total_delivered)]
            returned = _("%(returned)s returned", returned=record.total_returned)
            if record.total_returned:
                returned += f" ({record.return_rate:.0%})"
            parts.append(returned)
            if record.in_progress:
                parts.append(_("%(count)s on the way", count=record.in_progress))
            record.summary = _(
                "%(total)s orders: %(details)s", total=record.total_orders, details=', '.join(parts),
            )

    @api.depends('total_orders', 'total_delivered', 'total_returned')
    def _compute_risk(self):
        for record in self:
            finished = record.total_delivered + record.total_returned
            if not record.total_returned:
                record.risk = 'good' if record.total_delivered else 'new'
            elif (record.total_returned >= const.CUSTOMER_RECORD_HIGH_RETURNS
                  and record.total_returned / finished >= const.CUSTOMER_RECORD_HIGH_RETURN_RATE):
                record.risk = 'high'
            else:
                record.risk = 'some'

    @api.model
    def _ncm_fetch(self, client, environment, phone):
        """Ask NCM for `phone`'s record and store it. Raises NcmError."""
        data = client.get_customer_record(phone) or {}
        values = {
            'total_orders': _count(data.get('total_orders')),
            'total_delivered': _count(data.get('total_delivered')),
            'total_returned': _count(data.get('total_returned')),
            'ncm_last_update': parse_ncm_datetime(data.get('last_update')),
            'checked_date': fields.Datetime.now(),
        }
        record = self.sudo().search([('phone', '=', phone), ('environment', '=', environment)], limit=1)
        if record:
            record.write(values)
        else:
            record = self.sudo().create({'phone': phone, 'environment': environment, **values})
        return record
