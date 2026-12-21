# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
from datetime import timedelta

from odoo import _, api, fields, models

from odoo.addons.customer_notification.models.customer_notification_rule import CHANNELS
from odoo.addons.customer_notification.tools.fcm import FcmError

_logger = logging.getLogger(__name__)

# An app push that failed for a passing reason (network, Firebase busy) is tried again this
# many times, this many minutes apart.
APP_MAX_ATTEMPTS = 3
APP_RETRY_MINUTES = 5


class CustomerNotificationLog(models.Model):
    """Every message a stage asked for: first queued (so the order, payment or delivery never
    waits on mail servers, NestSMS or Firebase), then sent by a scheduled job. Also what
    stops the same stage from reaching a customer twice."""
    _name = 'customer.notification.log'
    _description = "Customer Notification"
    _order = 'id desc'
    _rec_name = 'stage_id'

    stage_id = fields.Many2one('customer.notification.stage', required=True, index=True, ondelete='cascade')
    channel = fields.Selection(CHANNELS, required=True)
    company_id = fields.Many2one('res.company', index=True)
    partner_id = fields.Many2one('res.partner', string="Customer", index=True, ondelete='cascade')
    res_model = fields.Char(string="Document Model", required=True, index=True)
    res_id = fields.Many2oneReference(string="Document ID", model_field='res_model', required=True, index=True)
    record_name = fields.Char(string="Document")
    document = fields.Reference(string="Open Document", selection='_selection_document', compute='_compute_document')
    state = fields.Selection([
        ('queued', "Queued"),
        ('sent', "Sent"),
        ('skipped', "Not sent"),
        ('failed', "Failed"),
    ], default='queued', required=True, index=True)
    note = fields.Text()
    attempts = fields.Integer()
    next_try = fields.Datetime(index=True)
    date_sent = fields.Datetime(string="Sent On")
    mail_template_id = fields.Many2one('mail.template', ondelete='set null')
    sms_template_id = fields.Many2one('sms.template', ondelete='set null')
    app_notification_id = fields.Many2one('customer.app.notification', string="App Notification", ondelete='set null')

    @api.model
    def _selection_document(self):
        return [(model.model, model.name) for model in self.env['ir.model'].sudo().search([('transient', '=', False)])]

    @api.depends('res_model', 'res_id')
    def _compute_document(self):
        for log in self:
            if log.res_model in self.env and log.res_id:
                log.document = f'{log.res_model},{log.res_id}'
            else:
                log.document = False

    # Queueing --------------------------------------------------------------------------------

    @api.model
    def _count_sent(self, record, stage, channel, states=('queued', 'sent')):
        return self.search_count([
            ('res_model', '=', record._name),
            ('res_id', '=', record.id),
            ('stage_id', '=', stage.id),
            ('channel', '=', channel),
            ('state', 'in', states),
        ])

    @api.model
    def _trigger_send(self):
        cron = self.env.ref('customer_notification.ir_cron_send_customer_notifications', raise_if_not_found=False)
        if cron:
            cron._trigger()

    # Sending ---------------------------------------------------------------------------------

    @api.model
    def _cron_send_queued(self, limit=500):
        now = fields.Datetime.now()
        logs = self.search([
            ('state', '=', 'queued'),
            '|', ('next_try', '=', False), ('next_try', '<=', now),
        ], order='id', limit=limit)
        in_cron = bool(self.env.context.get('ir_cron_progress_id'))
        if in_cron:
            self.env['ir.cron']._commit_progress(remaining=len(logs))
        for log in logs:
            log._send()
            if in_cron and not self.env['ir.cron']._commit_progress(processed=1):
                break

    def _send(self):
        """Send one queued message. Never raises: a problem is written on the row."""
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id).exists() if self.res_model in self.env else None
        if not record:
            self.write({'state': 'skipped', 'note': _("The document no longer exists.")})
            return
        try:
            with self.env.cr.savepoint():
                getattr(self, f'_send_{self.channel}')(record.sudo())
        except Exception as e:  # noqa: BLE001 - a broken template must not stop the queue
            _logger.exception("Customer notification %s (%s) failed", self.id, self.channel)
            self.write({'state': 'failed', 'note': str(e)[:1000]})

    def _send_email(self, record):
        template = self.mail_template_id
        if not template:
            self.write({'state': 'skipped', 'note': _("No email template.")})
            return
        partner = self.partner_id
        if not partner.email:
            self.write({'state': 'skipped', 'note': _("The customer has no email address.")})
            return
        # The template's own recipients (partner_to) are used: every template a stage offers
        # addresses the customer of its document.
        message = record.message_post_with_source(
            template,
            email_layout_xmlid=self.stage_id.email_layout_xmlid or 'mail.mail_notification_light',
            subtype_xmlid='mail.mt_comment',
        )
        self.write({
            'state': 'sent', 'date_sent': fields.Datetime.now(),
            'note': _("Email to %s queued in the outgoing mail.", partner.email) if message else False,
        })

    def _send_sms(self, record):
        if record._sms_nestsms_notify(self.sms_template_id, self.partner_id):
            self.write({'state': 'sent', 'date_sent': fields.Datetime.now()})
        else:
            self.write({'state': 'skipped', 'note': _(
                "No SMS: the customer has no Nepali mobile number, the number opted out of texts, "
                "or NestSMS isn't set up for this company."
            )})

    def _send_app(self, record):
        notification = self.app_notification_id
        if not notification:
            rule = self.env['customer.notification.rule']._get_rule(self.stage_id, record._customer_notification_company())
            title_src, body_src = rule._get_app_texts()
            lang = self.partner_id.lang or None
            render = self.env['mail.render.mixin'].with_context(lang=lang)._render_template
            title = render(title_src, record._name, record.ids, engine='inline_template')[record.id]
            body = render(body_src, record._name, record.ids, engine='inline_template')[record.id]
            target_model, target_id, url = record._customer_notification_app_target()
            notification = self.env['customer.app.notification'].sudo().create({
                'partner_id': self.partner_id.id,
                'company_id': self.company_id.id,
                'stage_id': self.stage_id.id,
                'title': (title or '').strip(),
                'body': (body or '').strip(),
                'res_model': target_model,
                'res_id': target_id,
                'url': url,
            })
            self.app_notification_id = notification
        try:
            result = notification._push()
        except FcmError as e:
            self.attempts += 1
            if e.retry and self.attempts < APP_MAX_ATTEMPTS:
                self.write({
                    'next_try': fields.Datetime.now() + timedelta(minutes=APP_RETRY_MINUTES),
                    'note': _("Push failed, will try again: %s", e.message),
                })
            else:
                self.write({
                    'state': 'failed',
                    'note': _("Saved in the customer's app inbox, but the push failed: %s", e.message),
                })
            return
        self.write({'state': 'sent', 'date_sent': fields.Datetime.now(), 'note': result})

    # Buttons ---------------------------------------------------------------------------------

    def action_send_again(self):
        """Queue a fresh copy, e.g. after fixing a template or the customer's number."""
        copies = self.create([{
            'stage_id': log.stage_id.id,
            'channel': log.channel,
            'company_id': log.company_id.id,
            'partner_id': log.partner_id.id,
            'res_model': log.res_model,
            'res_id': log.res_id,
            'record_name': log.record_name,
            'mail_template_id': log.mail_template_id.id,
            'sms_template_id': log.sms_template_id.id,
            'note': _("Sent again by %s.", self.env.user.name),
        } for log in self])
        self._trigger_send()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _("%s message(s) queued again.", len(copies)),
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_open_document(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.res_model,
            'res_id': self.res_id,
            'view_mode': 'form',
        }
