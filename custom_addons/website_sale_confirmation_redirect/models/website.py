from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    confirmation_redirect_delay = fields.Integer(
        string="Redirect to Home Page After",
        default=10,
        help="Seconds after which the order confirmation page takes the customer to the home "
             "page. 0: the customer stays on the page.",
    )

    _confirmation_redirect_delay_positive = models.Constraint(
        'CHECK(confirmation_redirect_delay >= 0)',
        "The redirect delay of the order confirmation page can't be negative.",
    )
