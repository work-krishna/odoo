# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import _, models

_logger = logging.getLogger(__name__)


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    def _customer_notify(self, stage_code, partner=None, channels=None, notify=True, note=None):
        """Tell each record's customer that `stage_code` happened, on the channels the company
        chose for that stage (Settings > Customer Notifications).

        Messages are only queued here; a scheduled job sends them right after the commit, so
        the calling flow (checkout, validation, courier webhook) never waits and a rollback
        sends nothing. A stage reaches the same document at most `max_per_record` times per
        channel, so repeats (a courier resending a status) are dropped.

        :param partner: who to tell; defaults to `_customer_notification_partner()`.
        :param channels: limit to these channels ('email', 'sms', 'app').
        :param notify: False records the messages as not sent (e.g. staff unticked
            "Notify customer"), for the history.
        :param note: why, shown in the history.
        :return: the queued (or skipped) `customer.notification.log` rows.
        """
        Log = self.env['customer.notification.log'].sudo()
        logs = Log
        stage = self.env['customer.notification.stage'].sudo()._get_by_code(stage_code)
        if not stage or not stage.active:
            return logs
        Rule = self.env['customer.notification.rule'].sudo()
        values_list = []
        for record in self:
            company = record._customer_notification_company()
            rule = Rule._get_rule(stage, company)
            wanted = [c for c in rule._enabled_channels() if channels is None or c in channels]
            if not wanted:
                continue
            customer = (partner or record._customer_notification_partner()).sudo()
            if not customer:
                _logger.info("No customer to tell about %s on %s %s", stage_code, record._name, record.id)
                continue
            # A message not sent on staff's word is recorded once, like a sent one.
            states = ('queued', 'sent') if notify else ('queued', 'sent', 'skipped')
            for channel in wanted:
                if Log._count_sent(record, stage, channel, states) >= max(stage.max_per_record, 1):
                    continue
                values = {
                    'stage_id': stage.id,
                    'channel': channel,
                    'company_id': company.id,
                    'partner_id': customer.id,
                    'res_model': record._name,
                    'res_id': record.id,
                    'record_name': record.display_name,
                    'state': 'queued' if notify else 'skipped',
                    'note': note or (False if notify else _("Not sent: staff chose not to notify the customer.")),
                }
                if channel == 'email':
                    values['mail_template_id'] = record._customer_notification_mail_template(stage, rule).id
                elif channel == 'sms':
                    values['sms_template_id'] = rule._get_sms_template().id
                values_list.append(values)
        if values_list:
            logs = Log.create(values_list)
            if any(values['state'] == 'queued' for values in values_list):
                Log._trigger_send()
        return logs

    def _customer_notification_partner(self):
        """The customer to tell about this record."""
        self.ensure_one()
        if 'partner_id' in self._fields:
            return self.partner_id
        return self.env['res.partner']

    def _customer_notification_company(self):
        self.ensure_one()
        if 'company_id' in self._fields and self.company_id:
            return self.company_id
        return self.env.company

    def _customer_notification_mail_template(self, stage, rule):
        """The email template for `stage` on this record. Override to fall back on another
        template, as orders do with the website's confirmation email."""
        self.ensure_one()
        return rule.mail_template_id or stage.default_mail_template_id

    def _customer_notification_app_target(self):
        """What an app notification about this record opens: (model, id, website path)."""
        self.ensure_one()
        url = self.get_portal_url() if hasattr(self, 'get_portal_url') else False
        return self._name, self.id, url or False

    def _customer_notification_customer_has_mobile(self):
        """Whether a text can be sent at all: used by forms to warn staff."""
        self.ensure_one()
        partner = self._customer_notification_partner()
        return bool(partner and (partner.phone_sanitized or partner.phone))
