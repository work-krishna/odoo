# Part of Odoo. See LICENSE file for full copyright and licensing details.

CONFIRMATION_STATES = [
    ('pending', "Waiting for confirmation"),
    ('confirmed', "Confirmed"),
    ('cancelled', "Cancelled"),
]

CONFIRMATION_MODES = [
    ('auto', "Automatic: confirm every order at checkout"),
    ('manual', "Manual: staff confirm every order"),
    ('manual_unpaid', "Manual for cash on delivery and pay on site; automatic for orders paid online"),
]

SELF_CANCEL_POLICIES = [
    ('never', "Not allowed"),
    ('placed', "Until we confirm the order"),
    ('packed', "Until the order is packed"),
]

UNREACHABLE_POLICIES = [
    ('manual', "Staff decide"),
    ('auto', "Cancel automatically"),
]

UNREACHABLE_CONDITIONS = [
    ('any', "Whichever limit comes first"),
    ('all', "Only when every limit is reached"),
]

CANCEL_CHANNELS = [
    ('staff', "Staff"),
    ('website', "Website"),
    ('android', "Android app"),
    ('ios', "iOS app"),
    ('system', "Automatic"),
]

# Self-cancel channel -> the reason recorded for it.
CHANNEL_REASONS = {
    'website': 'sale_order_confirmation.cancel_reason_customer_website',
    'android': 'sale_order_confirmation.cancel_reason_customer_android',
    'ios': 'sale_order_confirmation.cancel_reason_customer_ios',
}

CALL_OUTCOMES = [
    ('no_answer', "No answer"),
    ('unreachable', "Switched off / not reachable"),
    ('busy', "Busy, call back later"),
    ('wrong_number', "Wrong number"),
]

WEEKDAYS = [
    ('all', "Every day"),
    ('0', "Monday"),
    ('1', "Tuesday"),
    ('2', "Wednesday"),
    ('3', "Thursday"),
    ('4', "Friday"),
    ('5', "Saturday"),
    ('6', "Sunday"),
]

DEFAULT_ALERT_TZ = 'Asia/Kathmandu'
