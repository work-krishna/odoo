# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import models

from .models.res_company import TEMPLATE


def post_init_hook(env):
    # The field's default can't pick the template on install: the column comes before the data.
    env['res.company'].search([('sms_payment_received_template_id', '=', False)]).sms_payment_received_template_id = env.ref(TEMPLATE)
