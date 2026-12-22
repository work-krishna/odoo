# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.fields import Command
from odoo.tests import Form, tagged

from odoo.addons.sale_order_confirmation.tests.common import OrderConfirmationCommon


@tagged('post_install', '-at_install')
class TestOrderTracking(OrderConfirmationCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website.order_confirmation_mode = 'manual'

    def _steps(self, tracking, parcel=0):
        return [(step['key'], step['done'], step['current']) for step in tracking['parcels'][parcel]['steps']]

    def test_waiting_for_confirmation(self):
        order = self._order()
        self._checkout_cod(order)
        tracking = order._customer_tracking()
        self.assertEqual(tracking['state'], 'pending')
        self.assertEqual(tracking['status'], "Waiting for confirmation")
        self.assertIn(self.customer.phone, tracking['notice'])
        self.assertEqual(self._steps(tracking), [
            ('placed', True, True),
            ('confirmed', False, False),
            ('packed', False, False),
        ])

    def test_confirmed_then_packed(self):
        order = self._order()
        self._checkout_cod(order)
        self._confirm(order)
        tracking = order._customer_tracking()
        self.assertEqual(tracking['state'], 'active')
        self.assertEqual(tracking['status'], "Order confirmed")
        self.assertEqual(self._steps(tracking), [
            ('placed', True, False),
            ('confirmed', True, True),
            ('packed', False, False),
        ])

        picking = order.picking_ids
        picking.move_ids.quantity = 1
        picking.move_ids.picked = True
        picking.button_validate()
        tracking = order._customer_tracking()
        self.assertEqual(tracking['status'], "Packed")
        self.assertEqual(tracking['state'], 'done', "no courier: packing is the last step")

    def test_cancelled(self):
        order = self._order()
        self._checkout_cod(order)
        self._cancel(order)
        tracking = order._customer_tracking()
        self.assertEqual(tracking['state'], 'cancelled')
        self.assertEqual(tracking['notice'], self.reason_out_of_stock.customer_message)
        self.assertFalse(tracking['parcels'])

    def _return(self, picking, quantity, validate=True):
        wizard = Form(self.env['stock.return.picking'].with_context(
            active_ids=picking.ids, active_id=picking.id, active_model='stock.picking',
        )).save()
        wizard.product_return_moves.quantity = quantity
        returned = self.env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
        if validate:
            returned.move_ids.write({'quantity': quantity, 'picked': True})
            returned._action_done()
        return returned

    def test_returned(self):
        order = self._order(order_line=[Command.create({'product_id': self.product.id, 'product_uom_qty': 2})])
        self._checkout_cod(order)
        self._confirm(order)
        picking = order.picking_ids
        picking.move_ids.write({'quantity': 2, 'picked': True})
        picking.button_validate()
        self.assertEqual(order._customer_tracking()['state'], 'done')

        first = self._return(picking, 1, validate=False)
        tracking = order._customer_tracking()
        self.assertEqual((tracking['state'], tracking['status']), ('returning', "Return in progress"))
        self.assertEqual(len(tracking['parcels']), 1, "a return isn't a parcel to the customer")

        first.move_ids.write({'quantity': 1, 'picked': True})
        first._action_done()
        tracking = order._customer_tracking()
        self.assertEqual((tracking['state'], tracking['status']), ('returned', "Partly returned"))

        self._return(picking, 1)
        tracking = order._customer_tracking()
        self.assertEqual((tracking['state'], tracking['status']), ('returned', "Returned"))
        self.assertEqual(order._customer_tracking_values()['state'], 'returned')

    def test_app_values_are_plain_json(self):
        order = self._order()
        self._checkout_cod(order)
        self._confirm(order)
        values = order._customer_tracking_values()
        self.assertEqual(values['state'], 'active')
        step = values['parcels'][0]['steps'][1]
        self.assertEqual(step['key'], 'confirmed')
        self.assertIsInstance(step['date'], str)
        self.assertEqual(values['parcels'][0]['reference'], order.picking_ids.name)
