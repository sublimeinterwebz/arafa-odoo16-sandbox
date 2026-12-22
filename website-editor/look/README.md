# New look for the whole website (no module)

Each page is one website view that can be switched off on its own.

| Key | What | Inherits | Priority |
|---|---|---|---|
| `arafa_custom.look_base` | Fonts, colours, buttons, header, footer, phone bag. Called once by `look_site` | none (type QWeb) | 16 |
| `arafa_custom.look_site` | Puts `look_base` on every page, plus styles for the information, contact, sign-in, account, order and not-found pages | `website.layout` | 100 |
| `arafa_custom.look_home`, `look_home_end` | Homepage styles and script | none (type QWeb) | 16 |
| `arafa_custom.look_thanks` | The real store address on the contact thank-you page, in place of Odoo's sample one | `website.contactus_thanks` | 100 |
| `arafa_custom.look_card` | One product card with colour squares and +. Used by the homepage, shop and Similar Products | none (type QWeb) | 16 |
| `arafa_custom.look_product` | Product page | `website_sale.product` | 50 |
| `arafa_custom.look_bag` | Styles shared by the cart, address, payment and confirmation pages | none (type QWeb) | 16 |
| `arafa_custom.look_cart`, `look_cart_lines`, `look_checkout`, `look_address`, `look_payment`, `look_confirmation`, `look_address_on_payment`, `look_address_kanban` | One small view per page, calling `look_bag`. Styling only, no change to forms or payment. The bag shows line totals, and `lbag.js` (in `look_cart`) shows a tap on + or - at once and saves it behind | `website_sale.` + the same name | 100 |
| `arafa_custom.look_total` | Corrects Subtotal and Total Discount in the order summary: the `ecom_enhance` view counts the number of pieces twice from 2 up. The Total was always right | `website_sale.total` | 100 |
| `arafa_custom.look_shop` | Shop and category pages | `website_sale.products` | 100 |

- Install: create the views that inherit nothing first, then `look_site`, the page views and the homepage, with the matching `.xml` as the architecture.
- Undo one page: set its view to inactive.
- Undo everything: set `look_site` and all page views to inactive, then undo the homepage switch below.
- Change: edit the `.scss` or `.js`, run `build.py`, paste the new `.xml`.
- `look_product` needs `ecom_enhance` (accordion, sample and share blocks are only styled; if missing, nothing breaks).
- Colour options: use display type Color, or Radio when the colours only have codes (squares are then cut from the
  variant photos). Never Select, which shows a drop-down. Palace Colors was changed from Select to Radio on staging.
- One card with many designs inside (Solare): the design attribute's name contains "Design", its display type is Radio and
  "Show Separately on eCommerce" is off. Photos of the designs replace their codes, the first design value in stock leads
  the card and the product page, and only sizes that exist for a design are offered. With the switch on, each design gets
  its own card as before.
- Frequently Bought Together reads Accessory Products, and Similar Products reads Alternative Products,
  both on the product form (Sales tab). `pairings.json` holds the first set (staging ids).
- `look_address_on_payment`, `look_address_kanban` and `look_confirmation` also write out the customer's address:
  the `acc_enhance` module changes contact names in a way that leaves Odoo's own address text empty.

## Homepage switch

The new page holds the address `/` itself. Steps, in this order:

1. Old homepage (the website's own page at `/`): address to `/old-home`, unpublished. Keep it.
2. New homepage: address to `/`, name "Home", indexed on.
3. Website menu "Home": link it to the new page, address `/` (changing the page address in step 1 also moves this menu).
4. If the new page had another address before (`/arafa-home` on staging), add a 301 redirect from it to `/`.

Undo: remove the redirect, move the new page back to `/arafa-home`, give the old page the address `/`
and publish it, and link the "Home" menu to the old page again.
