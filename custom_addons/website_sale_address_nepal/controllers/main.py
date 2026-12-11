# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale


class NepalAddress(WebsiteSale):
    """Customer addresses for a shop that sells and delivers in Nepal only.

    Covers every customer address form: checkout (/shop/address), My Addresses (/my/address)
    and My Account (/my/account).
    - The country is always Nepal.
    - Province, NCM district and NCM delivery area are mandatory; City is "Area, District"
      and Province follows the district, so they always agree. Zip is not asked.
    - One optional field holds street, tole, house number and landmark (`street`).
    - Email is only required on the customer's own address and on billing addresses
      (invoices are emailed there). An extra delivery address needs a name and a phone.
    """

    def _get_nepal(self):
        return request.env.ref('base.np').sudo()

    def _get_default_country(self, **kwargs):
        return self._get_nepal()

    def _prepare_address_form_values(self, *args, **kwargs):
        values = super()._prepare_address_form_values(*args, **kwargs)
        nepal = self._get_nepal()
        values.update({
            'countries': nepal,
            'country': nepal,
            'country_states': nepal.state_ids,
            'zip_before_city': False,
        })
        return values

    def _get_mandatory_address_fields(self, country_sudo):
        fields = super()._get_mandatory_address_fields(country_sudo)
        return (fields - {'street', 'city', 'zip'}) | {'country_id', 'state_id', 'ncm_area_id'}

    def _get_mandatory_delivery_address_fields(self, country_sudo):
        return super()._get_mandatory_delivery_address_fields(country_sudo) - {'email'}

    def _parse_form_data(self, form_data):
        address_values, extra_form_data = super()._parse_form_data(form_data)
        address_values['country_id'] = self._get_nepal().id
        address_values['zip'] = False  # Not asked any more: don't keep a stale one.
        # Street, tole, house number and landmark share one field. A second line (an address
        # saved before, shown in that field too) joins it unless it is already there.
        street = address_values.get('street') or ''
        street2 = address_values.pop('street2', None) or ''
        if street2 and street2.lower() not in street.lower():
            address_values['street'] = ', '.join(filter(None, [street, street2]))
        if 'street' in address_values:
            address_values['street2'] = False
        if 'ncm_area_id' in address_values:
            area = request.env['ncm.area'].sudo().browse(address_values['ncm_area_id'] or []).exists()
            if area and area.active and area.branch_id.active:
                address_values['city'] = area._ncm_city()
                if province := area._ncm_province():
                    address_values['state_id'] = province.id
            else:
                address_values['ncm_area_id'] = False  # Reported as a missing field.
        return address_values, extra_form_data

    def _validate_address_values(
        self, address_values, partner_sudo, address_type, use_delivery_as_billing, required_fields, **kwargs
    ):
        current_partner = request.env['res.partner']._get_current_partner(**kwargs)
        if not current_partner or partner_sudo == current_partner:  # The customer's own address.
            required_fields = ','.join(filter(None, [required_fields, 'email']))
        return super()._validate_address_values(
            address_values, partner_sudo, address_type, use_delivery_as_billing, required_fields, **kwargs
        )
