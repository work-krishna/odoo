# Customer Notifications

For every stage of an order (placed, confirmed, packed, out for delivery...), choose whether the customer gets an **email**, an **SMS** (through NestSMS), and/or a **notification in the shop's Android and iOS apps**. You also choose which template each one uses.

This module is the engine: it doesn't define any stages itself. `sale_order_confirmation` adds the order, payment and packing stages; `sale_order_confirmation_ncm` adds the Nepal Can Move delivery stages.

## Setting up

**Settings → General Settings → Customer Notifications**

- **Stages & Channels**: one row per stage, for the current company. Tick Email, SMS and App, pick the email and SMS templates, and write the app notification's title and message. Placeholders such as `{{ object.name }}` are filled in from the order (or delivery). **Reset to Default** brings back a stage's original choices.
- **Notifications Sent**: the history. Every message is listed, including those not sent and why: no email address, no Nepali mobile number, staff chose not to notify, and so on. **Send again** queues a fresh copy, for example after fixing a customer's number.
- **Push notifications (Firebase)**: needed only once the apps exist. In the Firebase console, open *Project settings → Service accounts → Generate new private key* and paste the whole JSON file here with the project ID. Press **Check** to see that Google accepts it. For iOS, also upload the APNs key in Firebase (*Cloud Messaging → Apple app configuration*).

Without Firebase, app notifications are still kept in each customer's in-app inbox, which the app can list. They just don't pop up on the phone.

## How sending works

- Messages are **queued** when the stage happens, then sent right after the transaction commits by the *Customer Notifications: send* scheduled action. It runs at once when something is queued, and every 5 minutes as a fallback. A checkout, a courier webhook or a validation never waits on email, NestSMS or Firebase, and a rolled-back operation sends nothing.
- A stage reaches the same order (or delivery) **once per channel**. Some stages allow more ("We tried to call" and "Delivery attempt failed" allow 3). Repeats, such as the courier resending a status, are dropped.
- SMS follow the NestSMS rules: domestic route only, transactional wording, and the customer's opt-out list is respected.
- App pushes are retried twice, 5 minutes apart, when Firebase is unavailable. A phone whose app was removed is switched off automatically.

## Mobile app API

The app signs the customer in with Odoo's standard `/web/session/authenticate` (JSON-RPC, `db`, `login`, `password`) and keeps the session cookie. Every call below is a JSON-RPC `POST` (`{"jsonrpc": "2.0", "method": "call", "params": {...}}`) made as that customer.

| Route | Params | Returns |
| --- | --- | --- |
| `/customer_app/v1/device/register` | `token` (Firebase registration token), `platform` (`android`/`ios`), `app_version`, `device_name` | `{"device_id": 12}`. Call it after sign-in and whenever Firebase rotates the token. A token moves to whoever signs in on that phone. |
| `/customer_app/v1/device/unregister` | `token` | `{"unregistered": true}`. Call it on sign-out. |
| `/customer_app/v1/notifications` | `limit` (≤ 100, default 30), `offset`, `unread_only` | `{"notifications": [...], "unread": 3}`, newest first |
| `/customer_app/v1/notifications/read` | `ids` (list) or `all: true` | `{"marked": 2}` |

Each notification has this shape:

```json
{"id": 41, "title": "Order S00042 confirmed", "body": "Your order is confirmed. ...",
 "date": "2026-12-21 10:15:00", "is_read": false, "stage": "order_confirmed",
 "model": "sale.order", "res_id": 42, "url": "/my/orders/42?access_token=..."}
```

The push carries the same `notification_id`, `model`, `res_id`, `url` and `stage` in its `data`, so tapping it can open the right screen. The iOS badge is the unread count. Dates are UTC.

The order screens (status, steps, cancel) are served by `sale_order_confirmation`: see its README.

## For developers

- Queue a stage from any model with `mail.thread`: `record._customer_notify('order_packed')`. Optional arguments: `partner=` (who to tell), `channels=('sms', 'app')` (a subset), `notify=False` (record it as not sent), and `note=`.
- Add a stage with a `customer.notification.stage` record: a unique `code`, the `model` its templates are for, `max_per_record`, and the default channels and templates. Each company gets its setting row the first time the stage is used or the list is opened.
- Hooks a model can override: `_customer_notification_partner`, `_customer_notification_company`, `_customer_notification_mail_template` (fallback template), and `_customer_notification_app_target` (what the app opens).
- Tests: `odoo-bin -d <db> --test-tags /customer_notification`. Firebase and NestSMS are mocked.
