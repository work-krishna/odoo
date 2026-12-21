# Part of Odoo. See LICENSE file for full copyright and licensing details.

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.base.models.res_partner import _tz_get
from odoo.addons.sale_order_confirmation import const


class Website(models.Model):
    _inherit = 'website'

    order_confirmation_mode = fields.Selection(
        const.CONFIRMATION_MODES, string="Order Confirmation Mode", required=True, default='auto',
        help="Manual: orders stay “placed” until staff call the customer and confirm or cancel them.",
    )
    order_self_cancel = fields.Selection(
        const.SELF_CANCEL_POLICIES, string="Customers Can Cancel", required=True, default='placed',
        help="Whether customers can cancel their own orders on the website and in the app, and until when.",
    )
    order_unreachable_policy = fields.Selection(
        const.UNREACHABLE_POLICIES, string="Unreachable Customers", required=True, default='manual',
    )
    order_unreachable_attempts = fields.Integer(
        string="Cancel After Calls", default=3,
        help="Cancel once this many calls didn't reach the customer. 0: no limit on calls.",
    )
    order_unreachable_days = fields.Float(
        string="Cancel After Days", default=2,
        help="Cancel an order still waiting this many days after it was placed. 0: no limit on days.",
    )
    order_unreachable_condition = fields.Selection(
        const.UNREACHABLE_CONDITIONS, string="Cancel When", required=True, default='any',
    )
    order_alert_ids = fields.One2many('sale.confirmation.alert', 'website_id', string="Order Alerts")
    order_alert_tz = fields.Selection(
        _tz_get, string="Duty Time Zone", default=const.DEFAULT_ALERT_TZ,
        help="The time zone of the duty slots.",
    )
    order_alert_reminder_minutes = fields.Integer(
        string="Remind Every (minutes)", default=30,
        help="Remind the staff on duty about orders still waiting, this often. 0: no reminders.",
    )

    @api.constrains('order_unreachable_policy', 'order_unreachable_attempts', 'order_unreachable_days')
    def _check_unreachable_limits(self):
        for website in self:
            if website.order_unreachable_attempts < 0 or website.order_unreachable_days < 0:
                raise ValidationError(_("Limits for unreachable customers can't be negative."))
            if website.order_unreachable_policy == 'auto' and not (
                website.order_unreachable_attempts or website.order_unreachable_days
            ):
                raise ValidationError(_(
                    "To cancel orders automatically when customers can't be reached, set a number of calls, "
                    "a number of days, or both."
                ))

    def _order_alert_local_now(self, now=None):
        self.ensure_one()
        now = now or fields.Datetime.now()
        tz = pytz.timezone(self.order_alert_tz or const.DEFAULT_ALERT_TZ)
        return pytz.utc.localize(now).astimezone(tz).replace(tzinfo=None)

    def _order_alert_on_duty(self, now=None):
        """The staff on duty now, with how to reach each: {user: {'activity': bool, 'email': bool}}."""
        self.ensure_one()
        local_now = self._order_alert_local_now(now)
        duty = {}
        for alert in self.order_alert_ids.filtered('active'):
            if not alert._is_on_duty(local_now):
                continue
            for user in alert._get_users():
                channels = duty.setdefault(user, {'activity': False, 'email': False})
                channels['activity'] |= alert.notify_activity
                channels['email'] |= alert.notify_email
        return {user: channels for user, channels in duty.items() if channels['activity'] or channels['email']}
