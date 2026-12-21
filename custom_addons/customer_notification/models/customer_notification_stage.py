# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, tools


class CustomerNotificationStage(models.Model):
    """A moment in an order's life the customer can be told about: placed, confirmed, packed,
    out for delivery... Modules declare their stages as data; what is actually sent, and how,
    is each company's choice (`customer.notification.rule`). The defaults here only seed it."""
    _name = 'customer.notification.stage'
    _description = "Customer Notification Stage"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True, help="Technical name the code uses to announce this stage.")
    category = fields.Char(translate=True, help="Shown to group the stages, e.g. Order or Delivery.")
    description = fields.Text(translate=True, help="When this stage happens.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    model = fields.Char(
        string="Document", required=True,
        help="Technical name of the document the messages are rendered from, e.g. sale.order.",
    )
    max_per_record = fields.Integer(
        string="Times per Document", default=1,
        help="How many times one document can send this stage on each channel. Protects customers "
             "from repeats when a courier sends the same status again.",
    )
    email_layout_xmlid = fields.Char(
        default='mail.mail_notification_light',
        help="Technical: the email layout wrapped around the template.",
    )

    default_email = fields.Boolean(string="Email by Default")
    default_mail_template_id = fields.Many2one('mail.template', string="Default Email Template", ondelete='set null')
    default_sms = fields.Boolean(string="SMS by Default")
    default_sms_template_id = fields.Many2one('sms.template', string="Default SMS Template", ondelete='set null')
    default_app = fields.Boolean(string="App by Default")
    default_app_title = fields.Char(string="Default App Title", translate=True)
    default_app_body = fields.Text(string="Default App Message", translate=True)

    _code_uniq = models.Constraint('UNIQUE(code)', "Each stage needs its own code.")

    @api.model
    @tools.ormcache('code')
    def _get_id_by_code(self, code):
        return self.with_context(active_test=False).search([('code', '=', code)], limit=1).id

    @api.model
    def _get_by_code(self, code):
        return self.browse(self._get_id_by_code(code)).exists()

    @api.model_create_multi
    def create(self, vals_list):
        self.env.registry.clear_cache()
        return super().create(vals_list)

    def write(self, vals):
        if 'code' in vals:
            self.env.registry.clear_cache()
        return super().write(vals)

    def unlink(self):
        self.env.registry.clear_cache()
        return super().unlink()
