# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import format_duration

from odoo.addons.sale_order_confirmation.const import WEEKDAYS


class SaleConfirmationAlert(models.Model):
    """Who hears about new orders waiting for a call, how, and when they're on duty."""
    _name = 'sale.confirmation.alert'
    _description = "Order Confirmation Alert Recipient"
    _order = 'website_id, sequence, id'

    website_id = fields.Many2one('website', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    recipient_type = fields.Selection([
        ('team', "Sales team"),
        ('user', "Person"),
    ], string="Alert", required=True, default='team')
    team_id = fields.Many2one('crm.team', string="Sales Team")
    user_id = fields.Many2one('res.users', string="Person", domain=[('share', '=', False)])
    notify_activity = fields.Boolean(
        string="In Odoo", default=True,
        help="A “Confirm order” to-do on the order, which also notifies them in Odoo "
             "(and on their phone, if they use the Odoo app or allow browser notifications).",
    )
    notify_email = fields.Boolean(string="By Email", default=True)
    slot_ids = fields.One2many('sale.confirmation.alert.slot', 'alert_id', string="On Duty")
    slot_summary = fields.Char(string="When", compute='_compute_slot_summary')

    @api.constrains('recipient_type', 'team_id', 'user_id')
    def _check_recipient(self):
        for alert in self:
            if alert.recipient_type == 'team' and not alert.team_id:
                raise ValidationError(_("Choose the sales team to alert."))
            if alert.recipient_type == 'user' and not alert.user_id:
                raise ValidationError(_("Choose the person to alert."))

    @api.depends('slot_ids.dayofweek', 'slot_ids.hour_from', 'slot_ids.hour_to')
    def _compute_slot_summary(self):
        days = dict(WEEKDAYS)
        for alert in self:
            if not alert.slot_ids:
                alert.slot_summary = _("Always")
                continue
            alert.slot_summary = ', '.join(
                f"{days[slot.dayofweek]} {format_duration(slot.hour_from)}-{format_duration(slot.hour_to)}"
                for slot in alert.slot_ids
            )

    @api.depends('recipient_type', 'team_id', 'user_id')
    def _compute_display_name(self):
        for alert in self:
            alert.display_name = (alert.team_id if alert.recipient_type == 'team' else alert.user_id).display_name or ''

    def _get_users(self):
        """The internal users this line alerts."""
        self.ensure_one()
        if self.recipient_type == 'user':
            users = self.user_id
        else:
            users = self.team_id.member_ids or self.team_id.user_id
        return users.filtered(lambda u: u.active and not u.share)

    def _is_on_duty(self, local_dt):
        """Whether `local_dt` (naive, in the website's alert time zone) is inside a slot.
        No slots means always on duty."""
        self.ensure_one()
        if not self.slot_ids:
            return True
        hour = local_dt.hour + local_dt.minute / 60
        weekday = str(local_dt.weekday())
        return any(
            slot.dayofweek in ('all', weekday) and slot.hour_from <= hour < slot.hour_to
            for slot in self.slot_ids
        )


class SaleConfirmationAlertSlot(models.Model):
    _name = 'sale.confirmation.alert.slot'
    _description = "Order Confirmation Duty Slot"
    _order = 'dayofweek, hour_from, id'

    alert_id = fields.Many2one('sale.confirmation.alert', required=True, index=True, ondelete='cascade')
    dayofweek = fields.Selection(WEEKDAYS, string="Day", required=True, default='all')
    hour_from = fields.Float(string="From", required=True, default=9.0)
    hour_to = fields.Float(string="To", required=True, default=18.0)

    @api.constrains('hour_from', 'hour_to')
    def _check_hours(self):
        for slot in self:
            if not (0 <= slot.hour_from < slot.hour_to <= 24):
                raise ValidationError(_(
                    "A duty slot must start before it ends, within the same day (00:00 to 24:00). "
                    "For a night shift, add two slots: until 24:00, and from 00:00 the next day."
                ))
