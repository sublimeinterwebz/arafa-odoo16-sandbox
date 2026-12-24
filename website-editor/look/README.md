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
| `arafa_custom.look_summary`, `look_popover` | Website name in the order summary and the bag pop-up | `website_sale.cart_summary`, `website_sale.cart_popover` | 100 |
| `arafa_custom.look_orders` | Website name on the customer's order page, linked to that design | `sale.sale_order_portal_content` | 100 |
| `arafa_custom.look_total` | Corrects Subtotal and Total Discount in the order summary: the `ecom_enhance` view counts the number of pieces twice from 2 up. The Total was always right | `website_sale.total` | 100 |
| `arafa_custom.look_shop` | Shop and category pages | `website_sale.products` | 100 |

- Install: create the views that inherit nothing first, then `look_site`, the page views and the homepage, with the matching `.xml` as the architecture.
- Undo one page: set its view to inactive.
- Undo everything: set `look_site` and all page views to inactive, then undo the homepage switch below.
- Change: edit the `.scss` or `.js`, run `build.py`, paste the new `.xml`.
- `look_product` needs `ecom_enhance` (accordion, sample and share blocks are only styled; if missing, nothing breaks).
- Colour options: use display type Color, or Radio when the colours only have codes (squares are then cut from the
  variant photos). Never Select, which shows a drop-down. Palace Colors was changed from Select to Radio on staging.
- Website names: `x_website_name` and `x_website_shade` on `product.product` (manual, translated text fields, on the variant form
  above the description). Customers see the name on cards, picker, product page, bag, checkout and in search; the system name,
  code, stock and invoices never change. Empty means today's name. Codes with the same name are one card and one product
  page with the sizes of all of them; with different shades they get a Shade choice. Never leave the same name, shade and
  size visible on two codes: hide one (Website Hidden). `x_website_name` on `sale.order.line` (computed) shows it beside the
  system name on orders. Install the fields before the views.
  The "Sales: Order Confirmation" email shows it too: `mail_line_name.txt` replaces `line.product_id.name or ''` in its product cell, in each language.
- One card with many designs inside (Solare until 2026-12-23): the design attribute's name contains "Design", its display type is Radio and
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

## Burger menu
`lmenu.js` and the end of `lbase.scss` (both go into look_base): under 992 px the menu lies under the site and pushes it aside. It reads its links from Odoo's own header menu.

## Search
`lsearch.js` (in look_base) searches the list on /search-list, made by `look_search.xml` with the facts of every `look_card`. Popular searches: the first lines of `look_search.xml`.

## Collection pages (2026-12-24)
Each top category is a collection with its own page: its name and number of items, its sub-categories as pills, Filters and Sort (`look_shop`, `lshop.js`, `lshop.scss`). On /shop the pills open the collections.
- Filters use three manual fields: `x_filter_material` on the product (Sales tab, under Categories), `x_filter_colour` and `x_filter_colour_2` on the variant (box "Shop filters"). Empty means the piece only shows under "All". `filters.json` holds the first values (staging ids).
- Only options found in the collection are offered. Several choices in one group add up, the two groups narrow each other, and options that would find nothing are greyed out. The address keeps the choice: `?material=glass,ceramic` and `colour=blue`.
- Under a colour filter a card opens in the matching colour (`card_colours` in `look_card`).
- Price sorting uses the website price after discount. "Name" is left out of Sort.
- Install the fields before the views.
- The colour filter shows boxes. Their names are only for screen readers and the pointer (Hussain, 2026-12-24). A new colour value needs its colour in `.o_arafa_tone` (`lshop.scss`).
- `/shop?search=` matches words as `lsearch.js` does (plurals, other words for things, points); `build.py` takes the ALSO list from there. Odoo's own search only counts when nothing matches.
- QWeb: an inner comprehension must not use a variable of an outer one, and no comment may stand between `t-if` and `t-elif`.

## Whole product on every card (2026-12-24)
`lfit.js` (in look_base, view 3016) places each card and search photo when it loads: as large as possible with the
whole product in view, and the photo's own background carried on where the photo ends. Room and pattern photos still
fill the frame. No product data or photo files are changed, and new products need nothing. `ROOM` is the margin round
the product, `MANY` how far a pixel must differ from the background to count as product. `lgo.js` takes the background
along while the photo grows into the product page.
