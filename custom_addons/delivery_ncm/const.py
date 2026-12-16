# Part of Odoo. See LICENSE file for full copyright and licensing details.

API_URLS = {
    'demo': 'https://demo.nepalcanmove.com',
    'production': 'https://portal.nepalcanmove.com',
}

# The branch list is public. Production has the complete list (649 branches in Nov 2026); the
# demo server only knows a handful, so branches are always synced from production.
BRANCH_SOURCE_ENVIRONMENT = 'production'

# NCM allows 3 requests per second per vendor (burst throttle seen on the demo server).
MAX_REQUESTS_PER_SECOND = 3
TIMEOUT = (5, 20)  # (connect, read) seconds
CREATE_TIMEOUT = (5, 30)

RATE_CACHE_SECONDS = 24 * 3600
# NCM refuses an order whose package name is longer ("Package Name Too Long. 50 characters maximum.").
PACKAGE_MAX_LENGTH = 50
STATUS_BATCH_SIZE = 100  # NCM recommends at most 100 ids per bulk request.
STATUS_SYNC_MAX_AGE_DAYS = 90
WEBHOOK_EVENT_GIVE_UP_HOURS = 2

# Customer delivery record (/api/v2/vendor/ratings): the customer's orders, deliveries and
# returns across every NCM vendor, by phone number.
# A placed order is checked this long after its placement, not at once: the order confirmation
# email (sent by a cron with `sale.async_emails`) is rendered from a snapshot of the order for a few
# seconds, and a check writing on the order meanwhile makes that cron fail on a serialization error.
CUSTOMER_RECORD_CHECK_DELAY_MINUTES = 1
CUSTOMER_RECORD_REUSE_HOURS = 12  # an automatic check reuses an answer this recent
CUSTOMER_RECORD_CHECK_DAYS = 30  # placed orders younger than this are checked automatically
CUSTOMER_RECORD_RETRY_HOURS = 24  # a failed automatic check is retried hourly for this long
# "Frequent returns" (red): at least this many returns, making up at least this share of the
# customer's finished orders. Any other return shows as "Some returns" (orange).
CUSTOMER_RECORD_HIGH_RETURNS = 2
CUSTOMER_RECORD_HIGH_RETURN_RATE = 0.3
CUSTOMER_RECORD_RISKS = [
    ('new', "No NCM history"),
    ('good', "No returns"),
    ('some', "Some returns"),
    ('high', "Frequent returns"),
]

DELIVERY_TYPES = [
    ('Door2Door', "Door to door: NCM picks up and delivers"),
    ('Branch2Door', "Branch to door: we drop at the branch, NCM delivers"),
    ('Door2Branch', "Door to branch: NCM picks up, customer collects"),
    ('Branch2Branch', "Branch to branch: we drop, customer collects"),
]

# `type` parameter of /api/v1/shipping-rate for each order `delivery_type`.
RATE_TYPES = {
    'Door2Door': 'Pickup/Collect',
    'Branch2Door': 'Send',
    'Door2Branch': 'D2B',
    'Branch2Branch': 'B2B',
}

COLLECT_AT_BRANCH_TYPES = ('Door2Branch', 'Branch2Branch')

NCM_STATES = [
    ('created', "Order created"),
    ('pickup', "Sent for pickup"),
    ('picked_up', "Picked up"),
    ('in_transit', "In transit"),
    ('out_for_delivery', "Out for delivery"),
    ('delivered', "Delivered"),
    ('returning', "Returning"),
    ('returned', "Returned to us"),
    ('cancel_requested', "Cancellation requested"),
    ('cancelled', "Cancelled"),
    ('exception', "Needs attention"),
    ('unknown', "Other"),
]

FINAL_STATES = ('delivered', 'returned', 'cancelled')

# NCM status strings, lower-cased, mapped to our states. NCM has not published the full list
# (asked in our questions to NCM), so `status_to_state` falls back to keywords. Its webhook
# document (v1.4) gives the event labels, which can differ from the order's status.
STATUS_MAP = {
    'pickup order created': 'created',
    'drop off order created': 'created',
    'order created': 'created',
    'sent for pickup': 'pickup',
    'pickup complete': 'picked_up',
    'drop off order collected': 'picked_up',
    'dispatched': 'in_transit',
    'in transit': 'in_transit',
    'arrived': 'in_transit',
    'sent for delivery': 'out_for_delivery',
    'delivered': 'delivered',
    # Taken back into NCM's warehouse from a shipment, a rider or a return trip: usually a failed
    # delivery attempt, which NCM tries again. Not a return to us.
    'returned to warehouse': 'exception',
    'order marked return': 'returning',
    # On its way back to us with an NCM rider. Once it reaches us NCM shows the order as
    # "Delivered" again, with `vendor_return` set (see `status_to_state`).
    'sent to vendor': 'returning',
    'send to vendor': 'returning',
    'rtv delivered': 'returned',
    'returned to vendor': 'returned',
    'returned': 'returned',
    'cancelled': 'cancelled',
    'canceled': 'cancelled',
}


def is_true(value):
    """NCM sends flags such as `vendor_return` as the strings "True" and "False"."""
    if isinstance(value, str):
        return value.strip().lower() in ('true', '1', 'yes')
    return bool(value)


def status_to_state(status, vendor_return=False):
    """Map an NCM status string to one of `NCM_STATES`.

    `vendor_return` is NCM's flag for an order being returned to us. NCM keeps using its
    delivery statuses for that trip, so "Delivered" then means delivered back to us.
    """
    state = _status_to_state(status)
    if vendor_return and state not in ('returned', 'cancelled'):
        return 'returned' if state == 'delivered' else 'returning'
    return state


def _status_to_state(status):
    key = ' '.join((status or '').lower().split())
    if not key:
        return 'unknown'
    if key in STATUS_MAP:
        return STATUS_MAP[key]
    if 'cancel' in key:
        return 'cancelled'
    if 'return' in key:
        return 'returning'
    if any(word in key for word in ('hold', 'fail', 'undeliver', 'not received', 'refused')):
        return 'exception'
    if 'sent for delivery' in key or 'out for delivery' in key:
        return 'out_for_delivery'
    if any(word in key for word in ('transit', 'arrived', 'dispatch')):
        return 'in_transit'
    if 'pickup' in key:
        return 'pickup'
    return 'unknown'
