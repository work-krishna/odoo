# Nepal Delivery Addresses

For a shop that sells and delivers in Nepal only. It changes every customer address form: checkout, *My Addresses* and *My Account*.

| Field | Rule |
|---|---|
| Full name | mandatory |
| Email | mandatory on the customer's own address and on billing addresses, where invoices go; optional on extra delivery addresses (family, gifts) |
| Phone number | mandatory |
| Street/Tole/House no. & Landmark | one optional field, labelled "(optional)"; sent to Nepal Can Move first in the parcel address |
| Country | always Nepal, shown but not editable |
| Province | mandatory; choosing a district fills it in |
| District | mandatory; the list follows the chosen province |
| Delivery area | mandatory; Nepal Can Move area of the district |

City, Zip and the second address line are hidden. A second line saved before shows in the one street field, and saving puts both in Street. City is filled in as "Area, District", and Province always matches the district: Odoo takes it from the province Nepal Can Move gives the district's branches.

*My Account* no longer offers "Receive invoices" and "Electronic format". Invoices go by email as a PDF in the company's document layout, and customers can't change that through the website.

## On install

- Creates Nepal's 7 provinces if missing (Odoo has none for Nepal). It matches by code or name, so provinces made by hand are kept.
- Sets Nepal's address layout to street & landmark / "Area, District" / province / country. It shows the province by name, because its code (1-7) read like a house number. Uninstalling restores Odoo's default layout.

Addresses saved before the install have no province or delivery area. At checkout, Odoo sends the customer to the address form to complete them.

## Notes

- Requires `website_sale_ncm` (district and delivery area fields). The district/area list comes from the NCM branch sync.
- Expected test failures with this module installed:
  - `website_sale_ncm`'s tour (`website_sale_ncm_address_area`) types into the City field, which is now hidden.
  - `sms_nestsms_website_sale`'s checkout tests use a buyer whose address has no province or delivery area, so checkout stops at the address form first.
