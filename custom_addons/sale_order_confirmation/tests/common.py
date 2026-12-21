# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.fields import Command
from odoo.tests import new_test_user

from odoo.addons.payment_custom.tests.common import PaymentCustomCommon
from odoo.addons.sms_nestsms.tests.common import patch_nestsms


class OrderConfirmationCommon(PaymentCustomCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'sms_nestsms_api_key': 'nsms_live_test',
            'sms_brand_name': 'Flagship-Store',
            'country_id': cls.env.ref('base.np').id,
        })
        cls.website = cls.env['website'].create({'name': "Flagship", 'company_id': cls.company.id})
        cls.customer = cls.env['res.partner'].create({
            'name': "Sita Gurung",
            'email': 'sita@example.com',
            'phone': '+977 984-1234567',
            'country_id': cls.env.ref('base.np').id,
        })
        cls.product = cls.env['product.product'].create({
            'name': "Redmi 13 Pro+",
            'type': 'consu',
            'is_storable': True,
            'list_price': 1000.0,
            'taxes_id': [Command.clear()],
        })
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.env['stock.quant']._update_available_quantity(cls.product, cls.warehouse.lot_stock_id, 10)
        cls.salesman = new_test_user(
            cls.env, 'ram_salesman', groups='sales_team.group_sale_salesman', name="Ram Salesman",
            email='ram@example.com', notification_type='inbox',
        )
        cls.manager = new_test_user(
            cls.env, 'hari_manager', groups='sales_team.group_sale_manager', name="Hari Manager",
            email='hari@example.com', notification_type='inbox',
        )
        cls.team = cls.env['crm.team'].create({
            'name': "Phone Team",
            'company_id': cls.company.id,
            'member_ids': [Command.set(cls.salesman.ids)],
        })
        cls.website.write({'salesperson_id': cls.salesman.id, 'salesteam_id': cls.team.id})
        cls.cod_provider = cls._prepare_provider(code='custom', custom_mode='cash_on_delivery')
        cls.reason_out_of_stock = cls.env.ref('sale_order_confirmation.cancel_reason_out_of_stock')
        cls.reason_changed_mind = cls.env.ref('sale_order_confirmation.customer_reason_changed_mind')
        cls.method_call = cls.env.ref('sale_order_confirmation.confirm_method_call')

    def setUp(self):
        super().setUp()
        self.nestsms = patch_nestsms(self)
        self.tx_count = 0

    def _order(self, **values):
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'website_id': self.website.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1})],
            **values,
        })

    def _pay(self, order, provider=None, state='done'):
        """Checkout's payment step: COD (pending), or paid online (done)."""
        provider = provider or self.provider
        self.tx_count += 1
        tx = self._create_transaction(
            flow='direct',
            sale_order_ids=[order.id],
            state=state,
            provider_id=provider.id,
            payment_method_id=provider.payment_method_ids[:1].id,
            amount=order.amount_total,
            currency_id=order.currency_id.id,
            reference=f'{order.name}-{self.tx_count}',
            partner_id=order.partner_id.id,
        )
        tx._post_process()
        return tx

    def _checkout_cod(self, order):
        return self._pay(order, provider=self.cod_provider, state='pending')

    def _logs(self, record, code=None, state=None):
        domain = [('res_model', '=', record._name), ('res_id', '=', record.id)]
        if code:
            domain.append(('stage_id.code', '=', code))
        if state:
            domain.append(('state', '=', state))
        return self.env['customer.notification.log'].search(domain)

    def _channels(self, logs):
        return sorted(logs.mapped('channel'))

    def _confirm(self, order, user=None, notify=True, method=None):
        wizard = self.env['sale.order.confirm.wizard'].with_user(user or self.salesman).with_context(
            active_model='sale.order', active_id=order.id,
        ).create({'method_id': (method or self.method_call).id})
        wizard.notify_customer = notify
        wizard.action_confirm()

    def _cancel(self, order, reason=None, note=False, notify=True, user=None):
        wizard = self.env['sale.order.cancel.wizard'].with_user(user or self.salesman).with_context(
            active_model='sale.order', active_id=order.id,
        ).create({'reason_id': (reason or self.reason_out_of_stock).id, 'note': note})
        wizard.notify_customer = notify
        wizard.action_cancel_order()

    def _send_notifications(self):
        self.env['customer.notification.log']._cron_send_queued()
