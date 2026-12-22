# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.sale_order_confirmation import const

_logger = logging.getLogger(__name__)

ACTIVITY_TYPE = 'sale_order_confirmation.mail_activity_type_confirm_order'
REFUND_ACTIVITY_TYPE = 'mail.mail_activity_data_todo'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    confirmation_state = fields.Selection(
        const.CONFIRMATION_STATES, string="Confirmation", copy=False, readonly=True, index=True, tracking=True,
        help="Waiting: the customer placed the order and staff haven't confirmed or cancelled it yet.",
    )
    placed_date = fields.Datetime(string="Placed On", copy=False, readonly=True)
    confirmed_date = fields.Datetime(string="Confirmed On", copy=False, readonly=True)
    confirmed_by_id = fields.Many2one('res.users', string="Confirmed By", copy=False, readonly=True)
    confirm_method_id = fields.Many2one(
        'sale.order.confirm.method', string="Confirmed How", copy=False, readonly=True, tracking=True,
    )
    confirm_note = fields.Char(string="Confirmation Note", copy=False, readonly=True)
    cancel_reason_id = fields.Many2one(
        'sale.order.cancel.reason', string="Cancellation Reason", copy=False, readonly=True, tracking=True,
    )
    cancel_customer_reason_id = fields.Many2one(
        'sale.order.cancel.reason', string="Customer's Reason", copy=False, readonly=True,
        help="What the customer chose when they cancelled online.",
    )
    cancel_note = fields.Char(string="Cancellation Note", copy=False, readonly=True)
    cancel_channel = fields.Selection(const.CANCEL_CHANNELS, string="Cancelled Via", copy=False, readonly=True)
    cancel_date = fields.Datetime(string="Cancelled On", copy=False, readonly=True)
    cancelled_by_id = fields.Many2one('res.users', string="Cancelled By", copy=False, readonly=True)
    call_attempt_ids = fields.One2many('sale.order.call.attempt', 'order_id', string="Call Log", copy=False)
    call_attempt_count = fields.Integer(
        string="Missed Calls", compute='_compute_call_attempt_count', store=True,
    )
    confirmation_alerted_user_ids = fields.Many2many(
        'res.users', 'sale_order_confirmation_alerted_rel', 'order_id', 'user_id',
        string="Alerted Staff", copy=False, readonly=True,
    )
    confirmation_last_alert = fields.Datetime(copy=False, readonly=True)
    confirmation_waiting = fields.Char(string="Waiting", compute='_compute_confirmation_waiting')
    confirmation_paid_online = fields.Boolean(string="Paid Online", compute='_compute_confirmation_paid_online')
    confirmation_payment_label = fields.Char(string="Payment", compute='_compute_confirmation_paid_online')
    confirmation_partner_phone = fields.Char(related='partner_id.phone', string="Phone")
    confirmation_stock_warning = fields.Text(string="Stock", compute='_compute_confirmation_stock_warning')
    customer_cancel_message = fields.Char(
        string="Customer Is Told", compute='_compute_customer_cancel_message',
        help="The cancellation reason as the customer reads it.",
    )
    customer_notification_count = fields.Integer(compute='_compute_customer_notification_count')

    @api.depends('call_attempt_ids')
    def _compute_call_attempt_count(self):
        for order in self:
            order.call_attempt_count = len(order.call_attempt_ids)

    @api.depends('placed_date', 'confirmation_state')
    def _compute_confirmation_waiting(self):
        now = fields.Datetime.now()
        for order in self:
            if order.confirmation_state == 'pending' and order.placed_date:
                minutes = int((now - order.placed_date).total_seconds() // 60)
                if minutes < 60:
                    order.confirmation_waiting = _("%s min", minutes)
                elif minutes < 48 * 60:
                    order.confirmation_waiting = _("%(hours)s h %(minutes)02d min", hours=minutes // 60, minutes=minutes % 60)
                else:
                    order.confirmation_waiting = _("%s days", minutes // (24 * 60))
            else:
                order.confirmation_waiting = False

    @api.depends('transaction_ids.state', 'amount_total')
    def _compute_confirmation_paid_online(self):
        for order in self:
            paid = order._confirmation_is_paid_online()
            order.confirmation_paid_online = paid
            provider = order.sudo().transaction_ids.sorted('id')[-1:].provider_id
            order.confirmation_payment_label = _("Paid online") if paid else (provider.name or _("Not paid"))

    @api.depends('order_line.product_id', 'order_line.product_uom_qty', 'warehouse_id')
    def _compute_confirmation_stock_warning(self):
        for order in self:
            short = []
            for line in order.order_line.filtered(lambda l: l.product_id.is_storable and not l.display_type):
                free = line.product_id.with_context(warehouse_id=order.warehouse_id.id).free_qty
                needed = line.product_uom_id._compute_quantity(line.product_uom_qty, line.product_id.uom_id)
                if free < needed:
                    short.append(_(
                        "%(product)s: %(needed)s ordered, %(free)s free",
                        product=line.product_id.display_name, needed=needed, free=max(free, 0),
                    ))
            order.confirmation_stock_warning = '\n'.join(short) or False

    @api.depends('cancel_reason_id', 'cancel_customer_reason_id', 'cancel_note')
    def _compute_customer_cancel_message(self):
        for order in self:
            order.customer_cancel_message = order._confirmation_customer_cancel_message()

    def _compute_customer_notification_count(self):
        Log = self.env['customer.notification.log'].sudo()
        for order in self:
            order.customer_notification_count = Log.search_count(order._customer_notification_log_domain())

    @api.depends('state', 'placed_date')
    def _compute_type_name(self):
        super()._compute_type_name()
        for order in self:
            if order.placed_date and order.state in ('draft', 'sent', 'cancel'):
                order.type_name = _("Order")

    # Holding website orders --------------------------------------------------------------------

    def _confirmation_mode(self):
        self.ensure_one()
        return self.website_id.order_confirmation_mode if self.website_id else 'auto'

    def _confirmation_online_payments(self):
        """Money taken online (not cash on delivery, pay on site or bank transfer)."""
        self.ensure_one()
        # Salespeople without Invoicing rights can't read transactions.
        return self.sudo().transaction_ids.filtered(
            lambda tx: tx.state in ('authorized', 'done') and tx.provider_id.code != 'custom'
        )

    def _confirmation_is_paid_online(self):
        """Paid in full through an online payment provider."""
        self.ensure_one()
        return bool(self._confirmation_online_payments()) and self._is_confirmation_amount_reached()

    def _confirmation_hold_needed(self):
        """Whether confirming this order must wait for staff to call the customer."""
        self.ensure_one()
        if self.state not in ('draft', 'sent') or self.confirmation_state == 'confirmed':
            return False
        mode = self._confirmation_mode()
        if mode == 'manual':
            return True
        if mode == 'manual_unpaid':
            return not self._confirmation_is_paid_online()
        return False

    def action_confirm(self):
        """Website orders under manual confirmation are only *placed* by checkout, payment or
        any other automatic flow. They're confirmed by staff, through the confirmation wizard
        (context `sale_confirmation_approved`)."""
        if self.env.context.get('sale_confirmation_approved'):
            return super().action_confirm()
        held = self.filtered(lambda order: order._confirmation_hold_needed())
        if held:
            held._confirmation_place()
        rest = self - held
        return super(SaleOrder, rest).action_confirm() if rest else True

    def _confirmation_place(self):
        """Mark orders as placed: they stay quotations until staff confirm or cancel them."""
        now = fields.Datetime.now()
        self.filtered(lambda o: o.state == 'draft').with_context(tracking_disable=True).action_quotation_sent()
        new = self.filtered(lambda o: o.confirmation_state != 'pending')
        if not new:
            return
        # Assign the salesperson now, as website_sale does at confirmation (as superuser, so
        # OdooBot sends the assignment notice rather than the customer).
        new.with_user(SUPERUSER_ID).with_context(force_user_recomputation=True)._compute_user_id()
        for order in new:
            order.write({
                'confirmation_state': 'pending',
                'placed_date': order.placed_date or now,
            })
            order.message_post(
                body=_("Order placed by the customer. It waits for a call to confirm it."),
                subtype_xmlid='mail.mt_note',
            )
        new._customer_notify('order_placed')
        self.env['sale.order']._confirmation_trigger_alerts()

    def _action_confirm(self):
        res = super()._action_confirm()
        now = fields.Datetime.now()
        approved = self.env.context.get('sale_confirmation_approved')
        for order in self.filtered('website_id'):
            values = {}
            if not order.placed_date:
                values['placed_date'] = now
            if order.confirmation_state != 'confirmed':
                values.update(confirmation_state='confirmed', confirmed_date=now)
                if not order.confirm_method_id:
                    xmlid = (
                        'sale_order_confirmation.confirm_method_paid_online'
                        if order._confirmation_is_paid_online()
                        else 'sale_order_confirmation.confirm_method_automatic'
                    )
                    values['confirm_method_id'] = self.env.ref(xmlid).id
                if approved and not self.env.user._is_public() and not self.env.user.share:
                    values['confirmed_by_id'] = self.env.user.id
            if values:
                order.write(values)
        pending_activities = self.filtered(lambda o: o.activity_ids)
        if pending_activities:
            pending_activities.sudo().activity_feedback(
                [ACTIVITY_TYPE], feedback=_("Order confirmed."),
            )
        notify = self.env.context.get('sale_confirmation_notify', True)
        for order in self:
            # Website orders get the whole message; orders staff confirm in the backend keep
            # Odoo's habit: the email only when asked for (send_email), the text always.
            channels = None if order.website_id or self.env.context.get('send_email') else ('sms', 'app')
            order._customer_notify('order_confirmed', channels=channels, notify=notify)
        return res

    def _send_order_confirmation_mail(self):
        """The confirmation email is one of the channels of the “Order confirmed” stage."""
        notify = self.env.context.get('sale_confirmation_notify', True)
        for order in self:
            order._customer_notify('order_confirmed', channels=('email',), notify=notify)

    def _send_payment_succeeded_for_order_mail(self):
        """Website orders waiting for payment or for a call get the “Order placed” stage."""
        website_orders = self.filtered('website_id')
        for order in website_orders:
            if not order.placed_date:
                order.placed_date = fields.Datetime.now()
            order._customer_notify('order_placed')
        return super(SaleOrder, self - website_orders)._send_payment_succeeded_for_order_mail()

    def _customer_notification_mail_template(self, stage, rule):
        template = super()._customer_notification_mail_template(stage, rule)
        if stage.code == 'order_confirmed' and not rule.mail_template_id:
            return self._get_confirmation_template() or template
        return template

    def _has_to_be_signed(self):
        if self.confirmation_state == 'pending':
            return False
        return super()._has_to_be_signed()

    def _has_to_be_paid(self):
        if self.confirmation_state == 'pending':
            return False
        return super()._has_to_be_paid()

    def action_draft(self):
        res = super().action_draft()
        self.filtered('confirmation_state').write({
            'confirmation_state': False,
            'cancel_reason_id': False,
            'cancel_customer_reason_id': False,
            'cancel_note': False,
            'cancel_channel': False,
            'cancel_date': False,
            'cancelled_by_id': False,
            'confirmation_alerted_user_ids': [Command.clear()],
            'confirmation_last_alert': False,
        })
        return res

    # Confirming and cancelling -----------------------------------------------------------------

    def _confirmation_confirm(self, method, note=False, notify=True):
        """Confirm orders on staff's word (wizard)."""
        for order in self:
            if order.state not in ('draft', 'sent'):
                raise UserError(_("Order %s can't be confirmed: it isn't waiting for confirmation.", order.name))
        self.write({'confirm_method_id': method.id, 'confirm_note': note or False})
        self.with_context(
            sale_confirmation_approved=True, sale_confirmation_notify=notify, send_email=True,
        ).action_confirm()
        for order in self:
            order.message_post(
                body=_("Confirmed (%(method)s)%(note)s.", method=method.name, note=f": {note}" if note else ''),
                subtype_xmlid='mail.mt_note',
            )

    def _confirmation_customer_cancel_message(self):
        self.ensure_one()
        reason = self.cancel_reason_id
        if not reason:
            return False
        if reason.kind == 'channel':
            message = reason.customer_message or _("You cancelled it.")
            if self.cancel_customer_reason_id:
                message = _("%(message)s Reason: %(reason)s.", message=message.rstrip('.') + '.',
                            reason=self.cancel_customer_reason_id.customer_message or self.cancel_customer_reason_id.name)
            return message
        return reason.customer_message or self.cancel_note or False

    def _confirmation_cancel(self, reason, note=False, channel='staff', customer_reason=None, notify=True):
        """Cancel orders with a reason, and tell their customers (unless `notify` is False)."""
        now = fields.Datetime.now()
        user = self.env.user
        human = not user._is_public() and channel == 'staff'
        live = self.filtered(lambda o: o.placed_date or o.state == 'sale')
        paid = self.filtered(lambda o: o._confirmation_online_payments())
        for order in self:
            if order.state == 'cancel':
                raise UserError(_("Order %s is already cancelled.", order.name))
            order.write({
                'cancel_reason_id': reason.id,
                'cancel_customer_reason_id': customer_reason.id if customer_reason else False,
                'cancel_note': note or False,
                'cancel_channel': channel,
                'cancel_date': now,
                'cancelled_by_id': user.id if human else False,
                'confirmation_state': 'cancelled' if order in live else order.confirmation_state,
            })
        self.sudo()._action_cancel()
        for order in self:
            details = order.cancel_customer_reason_id.name or ''
            order.message_post(
                body=Markup("%s<br/>%s") % (
                    _("Order cancelled (%(channel)s): %(reason)s%(details)s",
                      channel=dict(const.CANCEL_CHANNELS)[channel], reason=reason.name,
                      details=f", {details}" if details else ''),
                    note or '',
                ),
                subtype_xmlid='mail.mt_note',
            )
        if self.activity_ids:
            self.sudo().activity_feedback([ACTIVITY_TYPE], feedback=_("Order cancelled."))
        for order in paid:
            order.sudo().activity_schedule(
                REFUND_ACTIVITY_TYPE,
                user_id=(order.user_id or self.env.ref('base.user_admin', raise_if_not_found=False) or self.env.user).id,
                summary=_("Refund the customer"),
                note=_("Order %s was paid online and has been cancelled: refund the payment "
                       "(and credit the invoice, if one was posted).", order.name),
            )
        live._customer_notify('order_cancelled', notify=notify)
        return True

    def _customer_can_cancel(self):
        """Whether the customer may cancel this order themselves (website or app)."""
        self.ensure_one()
        policy = self.website_id.order_self_cancel if self.website_id else 'never'
        if policy == 'never' or self.state == 'cancel' or not self.placed_date or self.locked:
            return False
        if self.state in ('draft', 'sent'):
            return self.confirmation_state == 'pending'
        if policy == 'packed' and self.state == 'sale':
            deliveries = self.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
            return not any(p.state == 'done' for p in deliveries)
        return False

    def _customer_cancel(self, channel, customer_reason=None, note=False):
        """A customer cancels their own order, from the website or an app."""
        self.ensure_one()
        if not self._customer_can_cancel():
            raise UserError(_("This order can no longer be cancelled online. Please contact us."))
        if customer_reason and customer_reason.kind != 'customer':
            raise UserError(_("Pick one of the offered reasons."))
        if customer_reason and customer_reason.requires_note and not (note or '').strip():
            raise UserError(_("Please tell us why you are cancelling."))
        reason = self.env.ref(const.CHANNEL_REASONS[channel])
        self.sudo()._confirmation_cancel(
            reason, note=(note or '').strip()[:500] or False, channel=channel, customer_reason=customer_reason,
        )
        # Let the team know: whoever was about to call can stop.
        self.sudo()._confirmation_alert_customer_cancelled()

    def _customer_cancel_reasons(self):
        """The reasons customers choose from when they cancel online."""
        return self.env['sale.order.cancel.reason'].sudo().search([('kind', '=', 'customer')])

    # Calls -------------------------------------------------------------------------------------

    def _confirmation_log_call(self, outcome, note=False, notify=True):
        """Record a call that didn't reach the customer; tell them we tried."""
        self.ensure_one()
        self.env['sale.order.call.attempt'].create({
            'order_id': self.id,
            'outcome': outcome,
            'note': note or False,
        })
        self.message_post(
            body=_("Call to %(phone)s: %(outcome)s%(note)s",
                   phone=self.partner_id.phone or '-', outcome=dict(const.CALL_OUTCOMES)[outcome],
                   note=f" ({note})" if note else ''),
            subtype_xmlid='mail.mt_note',
        )
        self._customer_notify('order_call_missed', notify=notify)
        if self._confirmation_unreachable_due():
            self._confirmation_cancel_unreachable()

    def _confirmation_unreachable_due(self):
        self.ensure_one()
        website = self.website_id
        if self.confirmation_state != 'pending' or not website or website.order_unreachable_policy != 'auto':
            return False
        checks = []
        if website.order_unreachable_attempts:
            checks.append(self.call_attempt_count >= website.order_unreachable_attempts)
        if website.order_unreachable_days and self.placed_date:
            checks.append(fields.Datetime.now() - self.placed_date >= timedelta(days=website.order_unreachable_days))
        if not checks:
            return False
        return all(checks) if website.order_unreachable_condition == 'all' else any(checks)

    def _confirmation_cancel_unreachable(self):
        reason = self.env.ref('sale_order_confirmation.cancel_reason_unreachable')
        for order in self:
            order.sudo()._confirmation_cancel(
                reason, note=_("Cancelled automatically: %(calls)s missed call(s), waiting since %(date)s.",
                               calls=order.call_attempt_count, date=order.placed_date),
                channel='system',
            )

    # Staff alerts ------------------------------------------------------------------------------

    @api.model
    def _confirmation_trigger_alerts(self):
        cron = self.env.ref('sale_order_confirmation.ir_cron_order_confirmation_alerts', raise_if_not_found=False)
        if cron:
            cron._trigger()

    @api.model
    def _cron_order_confirmation(self):
        """Every few minutes: cancel orders whose customer can't be reached (when set to), alert
        the staff on duty about new orders waiting for a call, and remind them of old ones."""
        orders = self.search([('confirmation_state', '=', 'pending'), ('state', 'in', ('draft', 'sent'))])
        due = orders.filtered(lambda o: o._confirmation_unreachable_due())
        for order in due:
            order._confirmation_cancel_unreachable()
        now = fields.Datetime.now()
        by_website = defaultdict(lambda: self.env['sale.order'])
        for order in orders - due:
            by_website[order.website_id] |= order
        for website, website_orders in by_website.items():
            duty = website._order_alert_on_duty(now)
            if not duty:
                continue  # nobody on duty: they're alerted when a slot starts
            reminder = website.order_alert_reminder_minutes
            for order in website_orders:
                new = {user: channels for user, channels in duty.items() if user not in order.confirmation_alerted_user_ids}
                if new:
                    order._confirmation_alert(new)
                elif reminder and order.confirmation_last_alert \
                        and now - order.confirmation_last_alert >= timedelta(minutes=reminder):
                    order._confirmation_alert(duty, reminder=True)

    def _confirmation_alert(self, recipients, reminder=False):
        """Alert `recipients` ({user: {'activity': bool, 'email': bool}}) about this order."""
        self.ensure_one()
        order = self.sudo()
        today = fields.Date.context_today(order)
        summary = _("Call %(customer)s to confirm", customer=order.partner_id.name or '')
        email_partners = self.env['res.partner']
        notify_partners = self.env['res.partner']
        for user, channels in recipients.items():
            if channels['activity']:
                has_todo = order.activity_ids.filtered(
                    lambda a: a.user_id == user and a.activity_type_id == self.env.ref(ACTIVITY_TYPE)
                )
                if not has_todo:
                    order.activity_schedule(
                        ACTIVITY_TYPE, date_deadline=today, user_id=user.id, summary=summary,
                        note=order._confirmation_alert_note(),
                    )
                elif reminder:
                    notify_partners |= user.partner_id
            # Someone who reads Odoo notifications by email already got the to-do by email.
            if channels['email'] and not (channels['activity'] and not reminder and user.notification_type == 'email'):
                email_partners |= user.partner_id
        if notify_partners:
            order.message_notify(
                partner_ids=notify_partners.ids,
                subject=_("%s is still waiting for confirmation", order.name),
                body=_("%(order)s has been waiting %(time)s for a call to confirm it.",
                       order=order.name, time=order.confirmation_waiting or ''),
            )
        if email_partners:
            template = self.env.ref('sale_order_confirmation.mail_template_order_to_confirm', raise_if_not_found=False)
            if template:
                template.with_context(order_alert_reminder=reminder).send_mail(
                    order.id,
                    email_values={'recipient_ids': [Command.set(email_partners.ids)]},
                    email_layout_xmlid='mail.mail_notification_light',
                )
        order.write({
            'confirmation_alerted_user_ids': [Command.link(user.id) for user in recipients],
            'confirmation_last_alert': fields.Datetime.now(),
        })

    def _confirmation_alert_note(self):
        self.ensure_one()
        lines = [
            _("Phone: %s", self.partner_id.phone or '-'),
            _("Total: %s", self.currency_id.format(self.amount_total)),
            _("Payment: %s", self.confirmation_payment_label),
        ]
        if self.confirmation_stock_warning:
            lines.append(_("Stock: %s", self.confirmation_stock_warning.replace('\n', '; ')))
        return Markup('<br/>').join(lines)

    def _confirmation_alert_customer_cancelled(self):
        """Tell whoever was alerted about this order that the customer cancelled it."""
        self.ensure_one()
        partners = self.confirmation_alerted_user_ids.partner_id | self.user_id.partner_id
        if partners:
            self.message_notify(
                partner_ids=partners.ids,
                subject=_("%s cancelled by the customer", self.name),
                body=_("The customer cancelled %(order)s online: no need to call. %(reason)s",
                       order=self.name, reason=self.customer_cancel_message or ''),
            )

    # Customer tracking -------------------------------------------------------------------------

    def _customer_notification_log_domain(self):
        self.ensure_one()
        pickings = self.picking_ids
        return [
            '|',
            '&', ('res_model', '=', 'sale.order'), ('res_id', '=', self.id),
            '&', ('res_model', '=', 'stock.picking'), ('res_id', 'in', pickings.ids),
        ]

    def action_open_customer_notifications(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('customer_notification.action_customer_notification_log')
        action['domain'] = self._customer_notification_log_domain()
        return action

    def _customer_tracking_tz(self):
        self.ensure_one()
        return self.website_id.order_alert_tz or const.DEFAULT_ALERT_TZ

    def _customer_tracking_parcels(self):
        """The order's deliveries, each with its steps, as the customer sees them."""
        self.ensure_one()
        deliveries = self.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel'
        ).sorted('id')
        parcels = []
        for index, picking in enumerate(deliveries or [self.env['stock.picking']], start=1):
            steps = [
                {
                    'key': 'placed',
                    'label': _("Order placed"),
                    'done': bool(self.placed_date) or self.state == 'sale',
                    'date': self.placed_date or (self.date_order if self.state == 'sale' else False),
                },
                {
                    'key': 'confirmed',
                    'label': _("Order confirmed"),
                    'done': self.state == 'sale',
                    'date': self.confirmed_date or (self.date_order if self.state == 'sale' else False),
                },
                {
                    'key': 'packed',
                    'label': _("Packed"),
                    'done': bool(picking) and picking.state == 'done',
                    'date': picking.date_done if picking else False,
                },
            ]
            notice = None
            if picking:
                courier_steps, notice = picking._customer_tracking_courier_steps()
            else:
                courier_steps = self.carrier_id._customer_tracking_steps_preview(self) if self.carrier_id else []
            steps += courier_steps
            done_indexes = [i for i, step in enumerate(steps) if step['done']]
            current = done_indexes[-1] if done_indexes else -1
            for i, step in enumerate(steps):
                step['current'] = i == current
                step.setdefault('detail', False)
            parcels.append({
                'picking': picking,
                'name': _("Parcel %(index)s of %(total)s", index=index, total=len(deliveries)) if len(deliveries) > 1 else False,
                'steps': steps,
                'current': current,
                'notice': notice,
                'finished': bool(steps) and current == len(steps) - 1,
            })
        return parcels

    @api.model
    def _customer_orders_domain(self, partner):
        """The orders a customer sees as theirs (My Orders, the apps): confirmed and placed
        orders, and cancelled ones that were orders (`confirmation_state` 'cancelled'). Not
        carts, quotations, or carts that checkout emptied and cancelled."""
        return [
            ('partner_id', 'child_of', [partner.commercial_partner_id.id]),
            '|', '|',
            ('state', '=', 'sale'),
            ('placed_date', '!=', False),
            ('confirmation_state', '=', 'cancelled'),
        ]

    def _customer_tracking_return(self):
        """Goods coming back to the shop: (state, status, notice), or None.

        Here: returns the shop records in Inventory (Return on a delivery). Carriers that bring
        undelivered parcels back (Nepal Can Move) add their own case."""
        self.ensure_one()
        returns = self.picking_ids.filtered(
            lambda p: p.return_id and p.picking_type_code == 'incoming' and p.state != 'cancel'
        )
        if not returns:
            return None
        moves = self.order_line.move_ids.filtered(lambda m: m.state == 'done')
        delivered = sum(moves.filtered(lambda m: m.location_dest_usage == 'customer').mapped('product_qty'))
        returned = sum(moves.filtered(lambda m: m.location_usage == 'customer').mapped('product_qty'))
        if returned <= 0:
            return 'returning', _("Return in progress"), _("A return is in progress for this order.")
        if returned < delivered:
            return 'returned', _("Partly returned"), _("We received part of this order back.")
        return 'returned', _("Returned"), _("We received this order back.")

    def _customer_tracking(self):
        """Everything the website and the apps show about the order's progress."""
        self.ensure_one()
        if self.state == 'cancel':
            return {
                'state': 'cancelled',
                'status': _("Cancelled"),
                'notice': self.customer_cancel_message or False,
                'parcels': [],
                'tz': self._customer_tracking_tz(),
            }
        parcels = self._customer_tracking_parcels()
        notice = False
        returned = self.state == 'sale' and self._customer_tracking_return()
        if self.confirmation_state == 'pending':
            state, status = 'pending', _("Waiting for confirmation")
            notice = _("We'll call you on %s to confirm your order.", self.partner_id.phone) if self.partner_id.phone \
                else _("We'll contact you to confirm your order.")
        elif returned:
            state, status, notice = returned
        elif not parcels or self.state != 'sale':
            state, status = 'placed', _("Order placed")
        else:
            slowest = min(parcels, key=lambda p: p['current'])
            state = 'done' if all(p['finished'] for p in parcels) else 'active'
            current = slowest['steps'][slowest['current']] if slowest['current'] >= 0 else None
            status = current['label'] if current else _("Order placed")
        return {
            'state': state,
            'status': status,
            'notice': notice,
            'parcels': parcels,
            'tz': self._customer_tracking_tz(),
        }

    def _customer_tracking_values(self):
        """`_customer_tracking` as plain JSON values, for the apps."""
        tracking = self._customer_tracking()
        return {
            'state': tracking['state'],
            'status': tracking['status'],
            'notice': tracking['notice'] or None,
            'parcels': [{
                'name': parcel['name'] or None,
                'notice': parcel['notice'] or None,
                'reference': parcel['picking'].name if parcel['picking'] else None,
                'steps': [{
                    'key': step['key'],
                    'label': step['label'],
                    'done': step['done'],
                    'current': step['current'],
                    'date': fields.Datetime.to_string(step['date']) if step['date'] else None,
                    'detail': step['detail'] or None,
                } for step in parcel['steps']],
            } for parcel in tracking['parcels']],
        }
