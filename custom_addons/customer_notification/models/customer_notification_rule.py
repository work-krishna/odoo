# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

CHANNELS = [
    ('email', "Email"),
    ('sms', "SMS"),
    ('app', "App"),
]


class CustomerNotificationRule(models.Model):
    """One company's choice for one stage: which channels tell the customer, with what."""
    _name = 'customer.notification.rule'
    _description = "Customer Notification Setting"
    _order = 'sequence, stage_id, id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda self: self.env.company)
    stage_id = fields.Many2one('customer.notification.stage', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(related='stage_id.sequence', store=True)
    category = fields.Char(related='stage_id.category')
    description = fields.Text(related='stage_id.description')
    stage_model = fields.Char(related='stage_id.model')
    active = fields.Boolean(related='stage_id.active', store=True)

    email = fields.Boolean()
    mail_template_id = fields.Many2one(
        'mail.template', string="Email Template", ondelete='set null',
        domain="[('model', '=', stage_model)]",
        help="Leave empty to use the stage's own default (for order confirmations: the website's confirmation email).",
    )
    sms = fields.Boolean(string="SMS")
    sms_template_id = fields.Many2one(
        'sms.template', string="SMS Template", ondelete='set null',
        domain="[('model', '=', stage_model)]",
    )
    app = fields.Boolean(string="App")
    app_title = fields.Char(
        translate=True,
        help="Title of the mobile app notification. Placeholders such as {{ object.name }} are filled in from the document.",
    )
    app_body = fields.Text(
        string="App Message", translate=True,
        help="Text of the mobile app notification. Placeholders such as {{ object.name }} are filled in from the document.",
    )

    _company_stage_uniq = models.Constraint(
        'UNIQUE(company_id, stage_id)', "Each stage has one setting per company.",
    )

    @api.constrains('sms', 'sms_template_id', 'app', 'app_title', 'app_body')
    def _check_content(self):
        for rule in self:
            if rule.sms and not (rule.sms_template_id or rule.stage_id.default_sms_template_id):
                raise ValidationError(_("Choose an SMS template for “%s”.", rule.stage_id.name))
            if rule.app and not (rule._get_app_texts()[0] and rule._get_app_texts()[1]):
                raise ValidationError(_("Write the app title and message for “%s”.", rule.stage_id.name))

    def _get_app_texts(self):
        self.ensure_one()
        return (
            self.app_title or self.stage_id.default_app_title or '',
            self.app_body or self.stage_id.default_app_body or '',
        )

    def _get_sms_template(self):
        self.ensure_one()
        return self.sms_template_id or self.stage_id.default_sms_template_id

    def _enabled_channels(self):
        self.ensure_one()
        return [channel for channel, _label in CHANNELS if self[channel]]

    @api.model
    def _prepare_values(self, stage, company):
        return {
            'company_id': company.id,
            'stage_id': stage.id,
            'email': stage.default_email,
            'mail_template_id': stage.default_mail_template_id.id,
            'sms': stage.default_sms and bool(stage.default_sms_template_id),
            'sms_template_id': stage.default_sms_template_id.id,
            'app': stage.default_app and bool(stage.default_app_title and stage.default_app_body),
            'app_title': stage.default_app_title,
            'app_body': stage.default_app_body,
        }

    @api.model
    def _get_rule(self, stage, company):
        """The company's setting for `stage`, created from the stage's defaults the first time."""
        rule = self.sudo().with_context(active_test=False).search(
            [('company_id', '=', company.id), ('stage_id', '=', stage.id)], limit=1,
        )
        if not rule:
            rule = self.sudo().create(self._prepare_values(stage, company))
        return rule

    @api.model
    def _ensure_rules(self, companies=None):
        """Create the missing settings, so every stage shows up in the list."""
        companies = companies or self.env['res.company'].sudo().search([])
        stages = self.env['customer.notification.stage'].sudo().search([])
        existing = {
            (rule.company_id.id, rule.stage_id.id)
            for rule in self.sudo().with_context(active_test=False).search([('company_id', 'in', companies.ids)])
        }
        self.sudo().create([
            self._prepare_values(stage, company)
            for company in companies for stage in stages
            if (company.id, stage.id) not in existing
        ])

    @api.model
    def action_open_rules(self):
        self._ensure_rules(self.env.companies)
        action = self.env['ir.actions.act_window']._for_xml_id('customer_notification.action_customer_notification_rule')
        action['domain'] = [('company_id', 'in', self.env.companies.ids)]
        return action

    def action_reset_to_default(self):
        for rule in self:
            values = self._prepare_values(rule.stage_id, rule.company_id)
            values.pop('company_id')
            values.pop('stage_id')
            rule.write(values)
