# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _send_confirmation_email(self):
        """A validated delivery is the “Packed” stage of Customer Notifications.

        It replaces Inventory's own confirmation email and text (and NestSMS's version of the
        text): installing this module carries their switches over to it and turns them off.
        The parent call still runs: it also hands parcels to the carrier (stock_delivery
        creates the Nepal Can Move order there).
        """
        super()._send_confirmation_email()
        for picking in self.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state == 'done' and p.sale_id):
            picking._customer_notify('order_packed')

    def _customer_notification_partner(self):
        self.ensure_one()
        return self.sale_id.partner_id or self._sms_nestsms_customer()

    def _customer_notification_app_target(self):
        """App notifications about a delivery open its order."""
        self.ensure_one()
        if self.sale_id:
            return self.sale_id._customer_notification_app_target()
        return super()._customer_notification_app_target()

    def _customer_tracking_courier_steps(self):
        """The carrier's steps after packing, for the customer: ([step dicts], notice or None).
        Carriers that report progress (Nepal Can Move) override this."""
        self.ensure_one()
        return [], None


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    def _customer_tracking_steps_preview(self, order):
        """The carrier's steps the customer can expect, before anything is packed."""
        return []
