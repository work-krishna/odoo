# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import _, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _customer_tracking_return(self):
        """Nepal Can Move brings back parcels it couldn't deliver: until the shop records the
        return in Inventory, the courier's status says where they are."""
        result = super()._customer_tracking_return()
        if result:
            return result
        states = set(self.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state == 'done' and p.delivery_type == 'ncm'
        ).mapped('ncm_state'))
        if 'returning' in states:
            # The parcel's notice on the tracker says the rest ("We will contact you").
            return 'returning', _("Returning to us"), False
        if 'returned' in states:
            return 'returned', _("Returned to us"), False
        return None
