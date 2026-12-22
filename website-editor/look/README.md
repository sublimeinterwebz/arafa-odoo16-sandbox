# New look for the shop pages (no module)

Each page is one website view that can be switched off on its own.

| Key | What | Inherits | Priority |
|---|---|---|---|
| `arafa_custom.look_base` | Fonts, colours, buttons, header, footer, phone bag. Called by the page views | none (type QWeb) | 16 |
| `arafa_custom.look_product` | Product page | `website_sale.product` | 50 |

- Install: create `look_base` first, then `look_product`, with the matching `.xml` as the architecture.
- Undo: set `look_product` to inactive. Nothing else was edited.
- Change: edit the `.scss` or `.js`, run `build.py`, paste the new `.xml`.
- `look_product` needs `ecom_enhance` (accordion, sample and share blocks are only styled; if missing, nothing breaks).
