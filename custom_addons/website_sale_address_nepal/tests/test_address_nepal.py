# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json

from odoo import http
from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.delivery_ncm.tests.common import NcmCommon
from odoo.addons.website_sale.tests.common import MockRequest
from odoo.addons.website_sale_address_nepal.controllers.main import NepalAddress


@tagged('post_install', '-at_install')
class TestNepalAddress(NcmCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.nepal = cls.env.ref('base.np')
        provinces = {state.code: state for state in cls.nepal.state_ids}
        cls.bagmati, cls.gandaki = provinces['3'], provinces['4']
        cls.area_tinkune = cls.env['ncm.area'].search([('name', '=', 'TINKUNE')])
        cls.portal_user = cls.env['res.users'].create({
            'name': "Ram Thapa",
            'login': 'np_portal',
            'password': 'np_portal',
            'email': 'ram.thapa@example.com',
            'group_ids': [Command.set([cls.env.ref('base.group_portal').id])],
        })
        cls.portal_partner = cls.portal_user.partner_id
        cls.portal_partner.write({
            'phone': '9841000000',
            'street': 'Tinkune Marg 4',
            'country_id': cls.nepal.id,
            'state_id': cls.bagmati.id,
            'city': 'Tinkune, Kathmandu',
            'ncm_area_id': cls.area_tinkune.id,
        })

    def _submit(self, **values):
        self.authenticate('np_portal', 'np_portal')
        response = self.url_open('/my/address/submit', data={
            'csrf_token': http.Request.csrf_token(self),
            'required_fields': 'name',
            **values,
        })
        self.assertEqual(response.status_code, 200)
        return json.loads(response.content)

    def test_install_data(self):
        self.assertEqual(sorted(self.nepal.state_ids.mapped('code')), ['1', '2', '3', '4', '5', '6', '7'])
        partner = self.env['res.partner'].create({
            'name': "Gita", 'street': 'Lakeside Road 6', 'street2': 'Near the boat station',
            'city': 'Lakeside, Kaski', 'state_id': self.gandaki.id, 'country_id': self.nepal.id,
        })
        self.assertEqual(
            partner._display_address(),
            "Lakeside Road 6\nNear the boat station\nLakeside, Kaski\nGandaki\nNepal",
        )

    def test_district_province_and_city(self):
        provinces = self.env['ncm.area']._ncm_frontend_district_provinces()
        self.assertEqual(provinces['KASKI'], self.gandaki.id)
        self.assertEqual(provinces['KATHMANDU'], self.bagmati.id)
        self.assertEqual(self.area_lakeside._ncm_province(), self.gandaki)
        self.assertEqual(self.area_lakeside._ncm_city(), 'Lakeside, Kaski')
        same_name = self.env['ncm.area'].create({'name': 'KATHMANDU', 'branch_id': self.branch_tinkune.id})
        self.assertEqual(same_name._ncm_city(), 'Kathmandu')

    def test_extra_delivery_address(self):
        """Name, phone, street and area are enough; country, province, city and zip are set from
        the area, whatever the request says."""
        result = self._submit(
            address_type='delivery',
            name="Gift Receiver",
            phone='9851000000',
            street='Lakeside Road, House no. 6',
            street2='Opposite the boat station',
            country_id=str(self.env.ref('base.in').id),
            state_id=str(self.bagmati.id),
            city='Somewhere else',
            zip='44600',
            ncm_district='KASKI',
            ncm_area_id=str(self.area_lakeside.id),
        )
        self.assertEqual(result, {'redirectUrl': '/my/addresses'})
        address = self.env['res.partner'].search([('name', '=', "Gift Receiver")])
        self.assertRecordValues(address, [{
            'parent_id': self.portal_partner.id,
            'type': 'delivery',
            'email': False,
            'street': 'Lakeside Road, House no. 6, Opposite the boat station',
            'street2': False,
            'country_id': self.nepal.id,
            'state_id': self.gandaki.id,
            'city': 'Lakeside, Kaski',
            'zip': False,
            'ncm_area_id': self.area_lakeside.id,
        }])

    def test_mandatory_fields(self):
        result = self._submit(address_type='delivery', name="Gift Receiver")
        self.assertEqual(
            set(result['invalid_fields']), {'phone', 'state_id', 'ncm_area_id'},
            "Email, street/landmark, city and zip are not required on an extra delivery address.",
        )
        archived = self.env['ncm.area'].create({'name': 'GONE', 'branch_id': self.branch_pokhara.id, 'active': False})
        result = self._submit(
            address_type='delivery', name="Gift Receiver", phone='9851000000',
            state_id=str(self.gandaki.id), ncm_area_id=str(archived.id),
        )
        self.assertEqual(result['invalid_fields'], ['ncm_area_id'])

    def test_own_and_billing_addresses_need_email(self):
        own = dict(
            partner_id=str(self.portal_partner.id), name="Ram Thapa", email='', phone='9841000000',
            street='Tinkune Marg 4', state_id=str(self.bagmati.id), ncm_area_id=str(self.area_tinkune.id),
        )
        self.assertIn('email', self._submit(address_type='delivery', **own)['invalid_fields'])
        billing = dict(own, partner_id='', name="Office")
        self.assertIn('email', self._submit(address_type='billing', **billing)['invalid_fields'])

    def test_old_two_line_address(self):
        """A second line saved before shows in the one field; saving keeps it once."""
        self.portal_partner.street2 = 'Near the park'
        self.authenticate('np_portal', 'np_portal')
        self.assertIn('value="Tinkune Marg 4, Near the park"', self.url_open('/my/account').text)
        result = self._submit(
            address_type='delivery', partner_id=str(self.portal_partner.id), name="Ram Thapa",
            email='ram.thapa@example.com', phone='9841000000', street='Tinkune Marg 4, Near the park',
            street2='Near the park', state_id=str(self.bagmati.id), ncm_area_id=str(self.area_tinkune.id),
        )
        self.assertEqual(result, {'redirectUrl': '/my/addresses'})
        self.assertRecordValues(self.portal_partner, [{'street': 'Tinkune Marg 4, Near the park', 'street2': False}])

    def test_country_info_required_fields(self):
        self.authenticate('np_portal', 'np_portal')
        url = f'/my/address/country_info/{self.nepal.id}'
        delivery = self.make_jsonrpc_request(url, {'address_type': 'delivery'})
        self.assertEqual(
            set(delivery['required_fields']), {'name', 'phone', 'country_id', 'state_id', 'ncm_area_id'},
        )
        billing = self.make_jsonrpc_request(url, {'address_type': 'billing'})
        self.assertIn('email', billing['required_fields'])

    def test_forms(self):
        self.authenticate('np_portal', 'np_portal')
        html = self.url_open('/my/address?address_type=delivery').text
        for text in (
            'Full name', 'Phone number', 'Street/Tole/House no. & Landmark', 'Province...',
            'id="div_street2" class="col-lg-12 mb-2 d-none"',
            'We sell and deliver within Nepal only.', f'data-province="{self.gandaki.id}"',
        ):
            self.assertIn(text, html)
        self.assertIn(f'<option value="{self.nepal.id}"', html)
        self.assertNotIn(f'<option value="{self.env.ref("base.in").id}"', html)
        self.assertIn('name="required_fields" value="name"', html)

        html = self.url_open('/my/account').text
        self.assertIn('value="Tinkune Marg 4"', html)
        self.assertIn('name="required_fields" value="name,email"', html)
        self.assertNotIn('name="invoice_sending_method"', html)
        self.assertNotIn('name="invoice_edi_format"', html)

    def test_invoice_settings_not_writable(self):
        fields = self.env['res.partner']._get_frontend_writable_fields()
        self.assertNotIn('invoice_sending_method', fields)
        self.assertNotIn('invoice_edi_format', fields)
        self.assertIn('ncm_area_id', fields)

    def test_checkout_completes_old_addresses(self):
        """An address saved before these rules (no province) sends the customer back to the form."""
        website = self.env['website'].get_current_website()
        with MockRequest(self.env, website=website):
            controller = NepalAddress()
            self.assertTrue(controller._check_delivery_address(self.portal_partner))
            self.assertFalse(controller._check_delivery_address(self.customer))
            self.assertEqual(controller._get_default_country(), self.nepal)

    def test_courier_gets_street_and_landmark(self):
        partner = self.env['res.partner'].create({
            'name': "Gita Shrestha",
            'phone': '9851000000',
            'street': 'Shantinagar, House no. 25, Opposite the school',
            'city': 'Lakeside, Kaski',
            'country_id': self.nepal.id,
            'state_id': self.gandaki.id,
            'ncm_area_id': self.area_lakeside.id,
        })
        picking = self._confirmed_order(partner=partner).picking_ids
        self.assertEqual(
            picking._ncm_address(), 'Shantinagar, House no. 25, Opposite the school, LAKESIDE, Kaski',
        )

    def test_tour(self):
        self.start_tour('/my/address?address_type=delivery', 'website_sale_address_nepal', login='np_portal')
        address = self.env['res.partner'].search([('name', '=', "Gift Receiver")])
        self.assertRecordValues(address, [{
            'street': 'Lakeside Road, House no. 6, opposite the boat station',
            'street2': False,
            'state_id': self.gandaki.id,
            'city': 'Lakeside, Kaski',
            'ncm_area_id': self.area_lakeside.id,
            'country_id': self.nepal.id,
        }])
        self.assertFalse(address.email)
