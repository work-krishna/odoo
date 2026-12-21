# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    order_confirmation_mode = fields.Selection(related='website_id.order_confirmation_mode', readonly=False)
    order_self_cancel = fields.Selection(related='website_id.order_self_cancel', readonly=False)
    order_unreachable_policy = fields.Selection(related='website_id.order_unreachable_policy', readonly=False)
    order_unreachable_attempts = fields.Integer(related='website_id.order_unreachable_attempts', readonly=False)
    order_unreachable_days = fields.Float(related='website_id.order_unreachable_days', readonly=False)
    order_unreachable_condition = fields.Selection(related='website_id.order_unreachable_condition', readonly=False)
    order_alert_tz = fields.Selection(related='website_id.order_alert_tz', readonly=False)
    order_alert_reminder_minutes = fields.Integer(related='website_id.order_alert_reminder_minutes', readonly=False)
    order_alert_count = fields.Integer(compute='_compute_order_alert_count')

    def _compute_order_alert_count(self):
        for settings in self:
            settings.order_alert_count = len(settings.website_id.order_alert_ids.filtered('active'))

    def action_open_order_alerts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('sale_order_confirmation.action_sale_confirmation_alert')
        action['domain'] = [('website_id', '=', self.website_id.id)]
        action['context'] = {'default_website_id': self.website_id.id}
        return action
