# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import controllers
from . import models

# Province by name, not by code: Nepal's provinces have the codes 1-7, which read like a
# house number at the end of an address line. City holds "Area, District"; Zip isn't asked.
NEPAL_ADDRESS_FORMAT = "%(street)s\n%(street2)s\n%(city)s\n%(state_name)s\n%(country_name)s"

# Odoo ships no provinces for Nepal; a database may already have them, made by hand.
NEPAL_PROVINCES = [
    ('1', "Koshi"),
    ('2', "Madhesh"),
    ('3', "Bagmati"),
    ('4', "Gandaki"),
    ('5', "Lumbini"),
    ('6', "Karnali"),
    ('7', "Sudurpashchim"),
]


def _post_init_hook(env):
    nepal = env.ref('base.np')
    nepal.address_format = NEPAL_ADDRESS_FORMAT
    existing = {state.code for state in nepal.state_ids} | {state.name.lower() for state in nepal.state_ids}
    env['res.country.state'].create([
        {'country_id': nepal.id, 'code': code, 'name': name}
        for code, name in NEPAL_PROVINCES
        if code not in existing and name.lower() not in existing
    ])


def _uninstall_hook(env):
    nepal = env.ref('base.np')
    if nepal.address_format == NEPAL_ADDRESS_FORMAT:
        nepal.address_format = env['res.partner']._get_default_address_format()
