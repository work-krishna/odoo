# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo.addons.sale_order_confirmation import mark_cancelled_orders

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    count = mark_cancelled_orders(cr)
    _logger.info("My Orders: %s order(s) cancelled before the module marked as cancelled orders.", count)
