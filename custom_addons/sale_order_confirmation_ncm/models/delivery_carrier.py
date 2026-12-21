# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, models

from odoo.addons.delivery_ncm import const as ncm_const


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    def _customer_tracking_steps_preview(self, order):
        if self.delivery_type != 'ncm':
            return super()._customer_tracking_steps_preview(order)
        collect = self.ncm_delivery_type in ncm_const.COLLECT_AT_BRANCH_TYPES
        labels = [
            ('ncm_picked_up', _("Picked up by Nepal Can Move")),
            ('ncm_in_transit', _("On the way")),
            ('ncm_arrived', _("Ready to collect at the branch") if collect else _("Arrived at the delivery branch")),
        ]
        if not collect:
            labels.append(('ncm_out_for_delivery', _("Out for delivery")))
        labels.append(('ncm_delivered', _("Collected") if collect else _("Delivered")))
        return [{'key': key, 'label': label, 'done': False, 'date': False, 'detail': False} for key, label in labels]
