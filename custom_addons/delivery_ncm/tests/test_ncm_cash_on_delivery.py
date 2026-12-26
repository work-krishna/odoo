# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json

from odoo.fields import Command
from odoo.tests import Form, tagged

from odoo.addons.delivery_ncm.tests.common import NcmCommon


@tagged('post_install', '-at_install')
class TestNcmCashOnDelivery(NcmCommon):
    """What the shop's payment status page does after a cash-on-delivery checkout."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cod_provider = cls.env.ref('delivery.payment_provider_cod')
        cls.cod_provider.write({'state': 'test', 'company_id': cls.env.company.id})
        cls.env['delivery.carrier'].search([('delivery_type', '=', 'ncm')]).write({
            'allow_cash_on_delivery': True,
            'ncm_api_token': 'test-token',
            'ncm_from_branch_id': cls.branch_tinkune.id,
        })

    def _checkout(self, carrier, pickup_branch=None):
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': self.phone_product.id, 'price_unit': 25000.0})],
        })
        rate = carrier.rate_shipment(order)
        self.assertTrue(rate['success'], rate.get('error_message'))
        order.set_delivery_line(carrier, rate['price'])
        if pickup_branch:
            order._set_pickup_location(json.dumps(pickup_branch._ncm_pickup_location_values()))
        tx = self.env['payment.transaction'].sudo().create({
            'provider_id': self.cod_provider.id,
            'payment_method_id': self.env.ref('delivery.payment_method_cash_on_delivery').id,
            'reference': order.name,
            'amount': order.amount_total,
            'currency_id': order.currency_id.id,
            'partner_id': self.customer.id,
            'operation': 'online_redirect',
            'sale_order_ids': [Command.set(order.ids)],
        })
        tx._set_pending()
        tx._post_process()
        return order

    def test_home_delivery(self):
        order = self._checkout(self.ncm)
        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.picking_ids.ncm_cod_amount, 25150.0)

    def test_collect_at_branch(self):
        collect = self.env.ref('delivery_ncm.delivery_carrier_ncm_branch')
        order = self._checkout(collect, pickup_branch=self.branch_pokhara)
        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.picking_ids.ncm_dest_branch_id, self.branch_pokhara)


@tagged('post_install', '-at_install')
class TestNcmCashToCollect(NcmCommon):
    """NCM collects what the customer owes on the order, whatever lines make up its total."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Discounts, gift cards and vouchers are lines of a service with a negative price.
        cls.reward_product, cls.setup_product = cls.env['product.product'].create([
            {'name': name, 'type': 'service', 'taxes_id': [Command.clear()]}
            for name in ("Discount", "Phone setup")
        ])
        cls.case_product = cls.env['product.product'].create({
            'name': 'Phone case', 'type': 'consu', 'taxes_id': [Command.clear()],
            'ncm_pickup_branch_id': cls.branch_newroad.id,
        })

    def _order(self, *lines, delivery=150.0):
        """`lines`: (product, quantity, unit price)"""
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [
                Command.create({'product_id': product.id, 'product_uom_qty': quantity, 'price_unit': price})
                for product, quantity, price in lines
            ],
        })
        order.set_delivery_line(self.ncm, delivery)
        order.action_confirm()
        return order

    def test_discount_and_gift_card(self):
        order = self._order(
            (self.phone_product, 1, 266999.0),
            (self.reward_product, 1, -26699.9),
            (self.reward_product, 1, -10000.0),
            delivery=99.0,
        )
        self.assertEqual(order.amount_total, 230398.1)
        self.assertEqual(order.picking_ids.ncm_cod_amount, 230398.1)
        self._route_created_order()
        self._validate(order.picking_ids)
        self.assertEqual(float(self._created_payload()['cod_charge']), 230398.1)

    def test_other_charges(self):
        order = self._order((self.phone_product, 1, 25000.0), (self.setup_product, 1, 500.0))
        self.assertEqual(order.picking_ids.ncm_cod_amount, 25650.0)

    def test_nothing_left_to_pay(self):
        order = self._order((self.phone_product, 1, 25000.0), (self.reward_product, 1, -25150.0))
        self.assertEqual(order.picking_ids.ncm_cod_amount, 0.0)

    def test_discount_changed_before_sending(self):
        order = self._order((self.phone_product, 1, 25000.0), (self.reward_product, 1, -1000.0))
        self.assertEqual(order.picking_ids.ncm_cod_amount, 24150.0)
        order.order_line.filtered(lambda line: line.price_unit < 0).price_unit = -2000.0
        self.assertEqual(order.picking_ids.ncm_cod_amount, 23150.0)

    def test_discounted_order_paid_partly_online(self):
        order = self._order((self.phone_product, 1, 25000.0), (self.reward_product, 1, -5000.0))
        provider = self.env.ref('delivery.payment_provider_cod')
        self.env['payment.transaction'].sudo().create({
            'provider_id': provider.id,
            'payment_method_id': self.env.ref('delivery.payment_method_cash_on_delivery').id,
            'reference': 'online-part',
            'amount': 10000.0,
            'currency_id': order.currency_id.id,
            'partner_id': self.customer.id,
            'sale_order_ids': [Command.set(order.ids)],
            'state': 'done',
        })
        order.invalidate_recordset(['amount_paid'])
        order.picking_ids._compute_ncm_cod_amount()
        self.assertEqual(order.picking_ids.ncm_cod_amount, 10150.0)

    def test_parcels_add_up_to_the_order(self):
        for reward in (-1000.0, -25600.0, -25650.0):
            with self.subTest(reward=reward):
                order = self._order(
                    (self.phone_product, 1, 25000.0),
                    (self.case_product, 1, 500.0),
                    (self.reward_product, 1, reward),
                )
                amounts = order.picking_ids.mapped('ncm_cod_amount')
                self.assertEqual(len(amounts), 2)
                self.assertGreaterEqual(min(amounts), 0.0)
                self.assertAlmostEqual(sum(amounts), order.amount_total, places=1)

    def test_free_items_only(self):
        order = self._order(
            (self.phone_product, 1, 0.0), (self.case_product, 1, 0.0), (self.setup_product, 1, 500.0),
            delivery=0.0,
        )
        self.assertEqual(sorted(order.picking_ids.mapped('ncm_cod_amount')), [0.0, 500.0])

    def test_backorder_of_a_discounted_order(self):
        order = self._order((self.phone_product, 2, 25000.0), (self.reward_product, 1, -5000.0))
        picking = order.picking_ids
        self.assertEqual(picking.ncm_cod_amount, 45150.0)
        self._route_created_order()
        picking.move_ids.quantity = 1
        picking.move_ids.picked = True
        picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=[]).button_validate()
        backorder = order.picking_ids - picking
        self.assertEqual(len(backorder), 1)
        self.assertAlmostEqual(picking.ncm_cod_amount + backorder.ncm_cod_amount, 45150.0, places=1)
        self.assertEqual(float(self._created_payload()['cod_charge']), picking.ncm_cod_amount)

    def test_editing_the_transfer_keeps_the_amount(self):
        order = self._order((self.phone_product, 2, 25000.0), (self.reward_product, 1, -5000.0))
        with Form(order.picking_ids) as picking_form:
            with picking_form.move_ids.edit(0) as move_form:
                move_form.quantity = 2
            self.assertEqual(picking_form.ncm_cod_amount, 45150.0)
        self.assertEqual(order.picking_ids.ncm_cod_amount, 45150.0)

    def test_parcel_without_pickup_branch(self):
        self.ncm.ncm_from_branch_id = False
        order = self._order((self.phone_product, 1, 25000.0), (self.reward_product, 1, -1000.0))
        self.assertFalse(order.picking_ids.ncm_from_branch_id)
        self.assertEqual(order.picking_ids.ncm_cod_amount, 24150.0)

        order = self._order((self.phone_product, 1, 25000.0), (self.case_product, 1, 500.0))
        self.assertEqual(len(order.picking_ids), 2)
        self.assertAlmostEqual(sum(order.picking_ids.mapped('ncm_cod_amount')), 25650.0, places=1)
