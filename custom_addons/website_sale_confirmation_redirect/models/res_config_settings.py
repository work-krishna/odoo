from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    confirmation_redirect_delay = fields.Integer(
        related='website_id.confirmation_redirect_delay',
        readonly=False,
    )
