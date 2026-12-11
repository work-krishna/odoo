# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import Counter
from string import capwords

from odoo import api, models

# NCM's province names → code of Odoo's Nepal provinces (base data: Koshi 1 ... Sudurpashchim 7).
NCM_PROVINCE_CODES = {
    'KOSHI': '1',
    'PROVINCE NO. 1': '1',
    'MADHESH': '2',
    'BAGMATI': '3',
    'GANDAKI': '4',
    'LUMBINI': '5',
    'KARNALI': '6',
    'SUDURPASCHIM': '7',
    'SUDURPASHCHIM': '7',
}


class NcmArea(models.Model):
    _inherit = 'ncm.area'

    @api.model
    def _ncm_frontend_district_provinces(self):
        """{district: Nepal province (res.country.state) id}, from the province NCM gives each
        of its branches. A district NCM files under several provinces goes with the most
        common one."""
        nepal = self.env.ref('base.np').sudo()
        by_code = {state.code: state.id for state in nepal.state_ids}
        by_name = {state.name.upper(): state.id for state in nepal.state_ids}
        groups = self.env['ncm.branch'].sudo()._read_group(
            [('district', '!=', False), ('province', '!=', False)], ['district', 'province'], ['__count'],
        )
        votes = {}
        for district, province, count in groups:
            state_id = by_code.get(NCM_PROVINCE_CODES.get(province)) or by_name.get(province)
            if state_id:
                votes.setdefault(district, Counter())[state_id] += count
        return {district: counter.most_common(1)[0][0] for district, counter in votes.items()}

    def _ncm_province(self):
        """Nepal province of this area's district, if NCM tells it."""
        self.ensure_one()
        state_id = self._ncm_frontend_district_provinces().get(self.district)
        return self.env['res.country.state'].sudo().browse(state_id)

    def _ncm_city(self):
        """The address's city line: "Area, District", or the district alone when they match."""
        self.ensure_one()
        area = capwords((self.name or '').lower())
        district = capwords((self.district or '').lower())
        if not district or area.lower() == district.lower():
            return area or district
        return f"{area}, {district}"
