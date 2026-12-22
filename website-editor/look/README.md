# New look for the shop pages (no module)

Each page is one website view that can be switched off on its own.

| Key | What | Inherits | Priority |
|---|---|---|---|
| `arafa_custom.look_base` | Fonts, colours, buttons, header, footer, phone bag. Called by the page views | none (type QWeb) | 16 |
| `arafa_custom.look_card` | One product card with colour squares and +. Used by the homepage, shop and Similar Products | none (type QWeb) | 16 |
| `arafa_custom.look_product` | Product page | `website_sale.product` | 50 |
| `arafa_custom.look_bag` | Styles shared by the cart, address, payment and confirmation pages | none (type QWeb) | 16 |
| `arafa_custom.look_cart`, `look_cart_lines`, `look_checkout`, `look_address`, `look_payment`, `look_confirmation`, `look_address_on_payment`, `look_address_kanban` | One small view per page, calling `look_bag`. Styling only, no change to forms or payment | `website_sale.` + the same name | 100 |
| `arafa_custom.look_shop` | Shop and category pages | `website_sale.products` | 100 |

- Install: create `look_base` and `look_card` first, then the page views and `/arafa-home`, with the matching `.xml` as the architecture.
- Undo: set the page view to inactive. Nothing else was edited.
- Change: edit the `.scss` or `.js`, run `build.py`, paste the new `.xml`.
- `look_product` needs `ecom_enhance` (accordion, sample and share blocks are only styled; if missing, nothing breaks).
- Frequently Bought Together reads Accessory Products, and Similar Products reads Alternative Products,
  both on the product form (Sales tab). `pairings.json` holds the first set (staging ids).
- `look_address_on_payment`, `look_address_kanban` and `look_confirmation` also write out the customer's address:
  the `acc_enhance` module changes contact names in a way that leaves Odoo's own address text empty.
