from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    confirmation_confetti = fields.Boolean(
        related='website_id.confirmation_confetti',
        readonly=False,
    )
