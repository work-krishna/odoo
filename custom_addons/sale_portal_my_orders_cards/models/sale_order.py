import hashlib

from odoo import fields, models
from odoo.tools.misc import limited_field_access_token

# Products shown on a card; the rest are counted ("+ 2 more items").
CARD_PRODUCTS = 3


def product_image_url(product):
    """The product's picture, with a token: customers also see the pictures of products that
    are no longer published. Shared with the invoice cards."""
    product = product.sudo()
    if not product:
        return '/web/static/img/placeholder.png'
    changed = max(filter(None, [product.write_date, product.product_tmpl_id.write_date]))
    unique = hashlib.sha512(str(changed).encode()).hexdigest()[:7]
    token = limited_field_access_token(product, 'image_128', scope='binary')
    return f'/web/image/product.product/{product.id}/image_128?unique={unique}&access_token={token}'


def format_quantity(env, quantity, unit):
    """The quantity without trailing zeros, and its unit when it isn't Units: '2', '1.5 kg'."""
    text = ('%.3f' % quantity).rstrip('0').rstrip('.')
    if unit and unit != env.ref('uom.product_uom_unit', raise_if_not_found=False):
        return f'{text} {unit.name}'
    return text


def first_line(text):
    """A delivery charge's or discount's name, without the details on its next lines."""
    return (text or '').split('\n', 1)[0]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _my_orders_card_values(self):
        """What the order's card in My Orders shows, besides its status."""
        self.ensure_one()
        lines = self.order_line.filtered(lambda line: not line.display_type and not line.is_downpayment)
        # Delivery charges and discounts (eCommerce loyalty) close the list, so the amounts add up.
        others = lines.filtered(
            lambda line: line._is_delivery() or ('is_reward_line' in line._fields and line.is_reward_line)
        )
        products = lines - others
        tz = self._customer_tracking_tz()
        ordered = self.placed_date or self.date_order
        return {
            'date': fields.Datetime.context_timestamp(self.with_context(tz=tz), ordered).date() if ordered else False,
            'products': products[:CARD_PRODUCTS],
            'more': len(products) - CARD_PRODUCTS if len(products) > CARD_PRODUCTS else 0,
            'others': others,
        }


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _my_orders_image_url(self):
        self.ensure_one()
        return product_image_url(self.product_id)

    def _my_orders_quantity(self):
        self.ensure_one()
        return format_quantity(self.env, self.product_uom_qty, self.product_uom_id)

    def _my_orders_name(self):
        self.ensure_one()
        return first_line(self.name or self.product_id.display_name)
