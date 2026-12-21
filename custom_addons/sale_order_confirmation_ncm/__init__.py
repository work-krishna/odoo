# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import models

# The NCM stages the old switches covered: {stage xmlid: company SMS template field or None}.
LEGACY_STAGES = {
    'sale_order_confirmation_ncm.stage_ncm_out_for_delivery': 'sms_ncm_out_for_delivery_template_id',
    'sale_order_confirmation_ncm.stage_ncm_failed_attempt': 'sms_ncm_failed_attempt_template_id',
    'sale_order_confirmation_ncm.stage_ncm_delivered': 'sms_ncm_delivered_template_id',
    'sale_order_confirmation_ncm.stage_ncm_ready_to_collect': None,
}
# Emails the old "Email Customers" box sent.
LEGACY_EMAIL_STAGES = (
    'sale_order_confirmation_ncm.stage_ncm_out_for_delivery',
    'sale_order_confirmation_ncm.stage_ncm_delivered',
    'sale_order_confirmation_ncm.stage_ncm_ready_to_collect',
)


def _ncm_carriers(env, company):
    return env['delivery.carrier'].with_context(active_test=False).search([
        ('delivery_type', '=', 'ncm'), ('company_id', 'in', [company.id, False]),
    ])


def post_init_hook(env):
    """Carry each company's NCM email and text choices (the delivery methods' "Email Customers"
    and "Text Customers" boxes) over to Customer Notifications, then untick the boxes so
    customers never get the same message twice."""
    Rule = env['customer.notification.rule']
    companies = env['res.company'].search([])
    Rule._ensure_rules(companies)
    for company in companies:
        carriers = _ncm_carriers(env, company)
        if not carriers:
            continue  # nothing set yet: the stages' defaults stand
        emailing = any(carriers.mapped('ncm_notify_customer'))
        texting = any(carriers.mapped('ncm_notify_customer_sms'))
        for stage_xmlid, template_field in LEGACY_STAGES.items():
            rule = Rule._get_rule(env.ref(stage_xmlid), company)
            values = {'sms': texting}
            if stage_xmlid in LEGACY_EMAIL_STAGES:
                values['email'] = emailing
            if template_field and company[template_field]:
                values['sms_template_id'] = company[template_field].id
            rule.write(values)
    env['delivery.carrier'].with_context(active_test=False).search([('delivery_type', '=', 'ncm')]).write({
        'ncm_notify_customer': False,
        'ncm_notify_customer_sms': False,
    })


def uninstall_hook(env):
    """Tick the delivery methods' boxes back as Customer Notifications says."""
    Rule = env['customer.notification.rule'].with_context(active_test=False)
    out_for_delivery = env.ref('sale_order_confirmation_ncm.stage_ncm_out_for_delivery', raise_if_not_found=False)
    if not out_for_delivery:
        return
    for company in env['res.company'].search([]):
        rule = Rule.search([('company_id', '=', company.id), ('stage_id', '=', out_for_delivery.id)], limit=1)
        if rule:
            _ncm_carriers(env, company).write({
                'ncm_notify_customer': rule.email,
                'ncm_notify_customer_sms': rule.sms,
            })
