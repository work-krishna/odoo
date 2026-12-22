# Order Confirmation by Phone

Website orders can wait for a call before they're confirmed. The customer places the order and hears "we received your order". The team on duty is alerted. A salesperson calls the customer, then confirms or cancels the order with a reason, and the customer is told. Afterwards the customer follows the order step by step on the website and in the apps: placed, confirmed, packed, then the courier's steps.

Depends on `customer_notification`, which sends every customer message (email, SMS, app). `sale_order_confirmation_ncm` adds Nepal Can Move's steps and installs itself when `delivery_ncm` is there.

## Settings

**Settings → Website → eCommerce** (per website):

- **Confirm Orders by Phone**
  - *Automatic*: every order is confirmed at checkout, as before.
  - *Manual*: staff confirm every order.
  - *Manual for cash on delivery and pay on site*: orders paid online are confirmed at once.
  - **Remind every** *N* minutes: orders still waiting are brought up again to the staff on duty (0 = never).
  - **Duty time zone**: the time zone of the duty slots below.
  - **Who gets alerted, and when**: one line per sales team or person, alerted in Odoo (a *Confirm Order by Phone* to-do on the order, which also notifies them) and/or by email, with duty slots such as *Every day 09:00–18:00*. A line without slots is always on duty. A night shift takes two slots: until 24:00, and from 00:00. When nobody is on duty, orders wait and the people of the next slot are alerted when it starts (checked every 5 minutes).
- **Customers Who Can't Be Reached**
  - *Staff decide*.
  - *Cancel automatically* after a number of missed calls and/or a number of days, whichever comes first, or only when both are reached.
- **Customers Cancel Their Orders** (website and apps): *Not allowed*, *Until we confirm the order*, or *Until the order is packed*. The customer picks a reason.

**Sales → Configuration → Order Confirmation**: alert lines, confirmation methods ("Confirmed over call"...), and cancellation reasons. Each reason has the wording the customer reads ("The item is out of stock.").

**Customer Notifications** (Settings → General Settings): which stages reach the customer, and on which channels.

## Daily use

- **Sales → Orders → To Confirm** lists the orders waiting, oldest first. Each row shows how long it has waited, the phone number, the payment, missed calls and a stock warning, with **Confirm**, **Missed call** and **Cancel** buttons. The same buttons are on the order form.
- **Confirm**: choose how (*Confirmed over call*, *in store*...) and add a note if needed. *Notify Customer* sends the "Order confirmed" email, SMS and app notification. Untick it to confirm silently.
- **Missed call**: logs the attempt and, unless you untick it, tells the customer "we tried to call you" (SMS and app by default), at most 3 times per order. With automatic cancellation, the dialog warns when this is the last allowed call, and logging it cancels the order.
- **Cancel**: choose a reason. The dialog shows what the customer will read, and warns when the parcel already left, when the order was paid online (a "Refund the customer" to-do is created), or when an invoice is posted. The list view's *Cancel* action asks for a reason too when placed orders are selected.
- Pending orders show as *Quotation Sent* in Odoo. They become *Sales Order* (with the delivery order) only once confirmed, so nothing is picked or reserved before the call.

## What the customer sees

- The thank-you page and the "we received your order" message say the shop will call, and on which number.
- **My Orders** lists every order of the customer, each with its status: *Waiting for confirmation*, *Packed*, *Out for delivery*, *Returned*, *Cancelled*... Placed orders are there (not under Quotations), and so are cancelled ones: an order cancelled after it was placed or confirmed has the confirmation state *Cancelled*. Carts and quotations stay out, even cancelled ones. Orders cancelled before this module was installed get that state when it is installed or upgraded to 1.1, if they had a delivery or an invoice.
- Returns: *Return in progress* once a return is created on a delivery, then *Partly returned* or *Returned* once it is validated. With Nepal Can Move, *Returning to us* and *Returned to us* while the courier brings an undelivered parcel back.
- The order page shows a step tracker per parcel, with dates, courier details and the amount to pay on delivery, plus **Cancel order** while the setting allows it. A cancelled order shows why.

## Old switches

The texts and emails this replaces are switched off at install, and their choices are carried over to Customer Notifications:

| Old switch | Now |
| --- | --- |
| NestSMS *Text on Order Confirmation* | *Order confirmed* → SMS |
| NestSMS *Text on Payment Received* | *Payment received* → SMS |
| Inventory *Email Confirmation* / *SMS Confirmation* on delivery validation | *Order packed* → Email / SMS |

Their settings are hidden. Uninstalling this module switches them back on as Customer Notifications had them.

## Mobile app API

Same session and JSON-RPC conventions as in `customer_notification`'s README.

| Route | Params | Returns |
| --- | --- | --- |
| `/customer_app/v1/orders` | `limit` (≤ 100, default 20), `offset` | `{"orders": [order], "total": 7}`, newest first |
| `/customer_app/v1/orders/<id>` | | the order, with `notice`, `parcels` and `cancel_reasons` |
| `/customer_app/v1/orders/<id>/cancel` | `platform` (`android`/`ios`), `reason_id`, `note` (required when the reason's `requires_note`) | the cancelled order |

```json
{"id": 42, "name": "S00042", "date": "2026-12-21 10:15:00", "amount_total": 25150.0, "currency": "NPR",
 "state": "active", "status": "Out for delivery", "can_cancel": false, "url": "/my/orders/42?access_token=...",
 "notice": null,
 "parcels": [{"name": null, "reference": "WH/OUT/00042", "notice": null, "steps": [
   {"key": "placed", "label": "Order placed", "done": true, "current": false, "date": "2026-12-21 10:15:00", "detail": null},
   {"key": "ncm_out_for_delivery", "label": "Out for delivery", "done": true, "current": true,
    "date": "2026-12-23 04:10:00", "detail": "To pay on delivery: Rs. 25,150.00"}]}],
 "cancel_reasons": []}
```

`state` is `pending` (waiting for a call), `placed`, `active`, `done`, `returning`, `returned` or `cancelled`. The list has the same orders as My Orders. Dates are UTC. Another customer's order answers "This order does not exist."

## Deploying

New stored fields: install it, don't just pull the code. Run `-i customer_notification,sale_order_confirmation` on each database, right after the code is deployed. `sale_order_confirmation_ncm` follows by itself where `delivery_ncm` is installed. Then choose the mode and the alert lines in Website settings. Websites start in *Automatic* mode, so nothing changes for customers until you switch.

Upgrading to 1.1 (My Orders lists cancelled and returned orders): `-u sale_order_confirmation` on each database. It marks the orders cancelled before the module (see *What the customer sees*) and changes portal templates, so pulling the code alone isn't enough.

Tests: `odoo-bin -d <db> --test-tags /sale_order_confirmation`.
