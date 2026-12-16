# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import models

from .models.res_company import TEMPLATES


def post_init_hook(env):
    # The fields' defaults can't pick the templates on install: the columns come before the data.
    for field, xmlid in TEMPLATES.values():
        env['res.company'].search([(field, '=', False)])[field] = env.ref(xmlid)
