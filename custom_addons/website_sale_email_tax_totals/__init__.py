from . import models


def uninstall_hook(env):
    env['mail.template']._website_sale_email_tax_totals_restore()
