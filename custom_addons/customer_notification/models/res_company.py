# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    customer_app_fcm_project_id = fields.Char(
        string="Firebase Project ID", groups='base.group_system',
        help="The project ID of the Firebase project the Android and iOS apps use.",
    )
    customer_app_fcm_credentials = fields.Text(
        string="Firebase Service Account Key", groups='base.group_system',
        help="The service account key (JSON) from Firebase console > Project settings > Service accounts.",
    )
