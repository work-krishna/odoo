from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    confirmation_confetti = fields.Boolean(
        string="Confetti on Order Confirmation",
        default=True,
        help="Confetti pops over the order confirmation page when the order went through.",
    )
