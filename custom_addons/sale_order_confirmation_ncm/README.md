# Order Tracking: Nepal Can Move

Adds Nepal Can Move's progress to the customer's order tracker (`sale_order_confirmation`). Each step is a stage of Customer Notifications, so you choose per step whether the customer gets an email, an SMS and/or an app notification. It installs itself when `sale_order_confirmation` and `delivery_ncm` are both installed.

## Steps

| NCM status | Customer's step | Stage (default channels) |
| --- | --- | --- |
| Pickup Complete, Drop Off Order Collected | Picked up by Nepal Can Move | *Picked up by the courier* (app) |
| Dispatched, In Transit | On the way to *branch* | *On the way* (app) |
| Arrived | Arrived at the *branch* branch | *Arrived at the delivery branch* (app) |
| Arrived, collect-at-branch service | Ready to collect at the *branch* branch | *Ready to collect at the branch* (email, SMS, app) |
| Sent for Delivery | Out for delivery, with the amount to pay | *Out for delivery* (email, SMS, app) |
| Out for delivery, then back at the branch, on hold or returning | notice on the tracker | *Delivery attempt failed* (SMS, app; at most 3 per parcel) |
| Delivered | Delivered / Collected | *Delivered* (email, SMS, app) |
| Order Marked Return, Sent to Vendor... | notice: on its way back to us | *Returning to the shop* (off) |

- Statuses that don't move the parcel along send nothing: order created, rider sent for pickup, holds.
- A step the customer was already told about isn't repeated when NCM resends it.
- When NCM jumps several steps between two updates, only the newest is sent.
- When the parcel is delivered from the branch that picked it up, the tracker skips *On the way* and *Arrived*, since NCM sends no such statuses for it.

At install, each company's choices on its NCM delivery methods carry over. "Email Customers" turns on email for out for delivery, ready to collect and delivered. "Text Customers" turns on SMS for those and for failed attempts, keeping the company's NCM SMS templates. The boxes are then cleared and hidden on the delivery methods. Uninstalling ticks them back as *Out for delivery* had them.

The email templates send to the order's customer (not the delivery address contact) and link to the order tracker.

Tests: `odoo-bin -d <db> --test-tags /sale_order_confirmation_ncm`.
