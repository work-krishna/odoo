# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import controllers
from . import models
from . import wizard

# Company switches of the texts and emails that Customer Notifications takes over:
# {company field: (stage xmlid, channel)}.
LEGACY_SWITCHES = {
    'sms_notify_order_confirmed': ('sale_order_confirmation.stage_order_confirmed', 'sms'),
    'sms_notify_payment_received': ('sale_order_confirmation.stage_payment_received', 'sms'),
    'stock_move_email_validation': ('sale_order_confirmation.stage_order_packed', 'email'),
    'stock_text_confirmation': ('sale_order_confirmation.stage_order_packed', 'sms'),
}


def post_init_hook(env):
    """Carry each company's current choices over to Customer Notifications, then switch the
    old texts and emails off, so customers never get the same message twice."""
    Rule = env['customer.notification.rule']
    companies = env['res.company'].search([])
    Rule._ensure_rules(companies)
    for company in companies:
        for field, (stage_xmlid, channel) in LEGACY_SWITCHES.items():
            stage = env.ref(stage_xmlid)
            values = {channel: bool(company[field])}
            if field == 'stock_text_confirmation':
                values[channel] = company._get_text_validation('sms')
            Rule._get_rule(stage, company).write(values)
        # Keep the texts the company picked.
        confirmed = Rule._get_rule(env.ref('sale_order_confirmation.stage_order_confirmed'), company)
        if company.sms_order_confirmed_template_id:
            confirmed.sms_template_id = company.sms_order_confirmed_template_id
        payment = Rule._get_rule(env.ref('sale_order_confirmation.stage_payment_received'), company)
        if company.sms_payment_received_template_id:
            payment.sms_template_id = company.sms_payment_received_template_id
    companies.write({field: False for field in LEGACY_SWITCHES})


def uninstall_hook(env):
    """Give the old switches back what Customer Notifications says, so the customer texts and
    emails carry on without this module."""
    Rule = env['customer.notification.rule'].with_context(active_test=False)
    for company in env['res.company'].search([]):
        values = {}
        for field, (stage_xmlid, channel) in LEGACY_SWITCHES.items():
            stage = env.ref(stage_xmlid, raise_if_not_found=False)
            rule = stage and Rule.search([('company_id', '=', company.id), ('stage_id', '=', stage.id)], limit=1)
            if rule:
                values[field] = bool(rule[channel])
        if values.get('stock_text_confirmation'):
            values['stock_confirmation_type'] = 'sms'
        company.write(values)
