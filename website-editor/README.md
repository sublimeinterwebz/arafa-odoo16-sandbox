# New homepage built with the website editor (no module)

`page.xml` is the full view of the homepage on staging (at `/`, first built at `/arafa-home`).
It needs no installed module beyond `ecom_enhance`, which the server already has, and the
views in `look/`, which hold its styles and script.

- To install it by hand: create a page at `/arafa-home`, open Site > HTML/CSS
  Editor, and paste `page.xml`, replacing each `{{img:name.jpg}}` with the URL of
  the uploaded picture.
- Hero, categories, heritage and assurance are editable blocks.
- Products and prices are read from the shop. Tag products "Best Seller", "New Arrival" or
  "Arafa's Pick" to choose them; otherwise the shop order is used. Tagged products follow the shop order in every tab.
  One exception is written into the page: Print Duvet Cover Set (28015, Milky Way) is seventh in Arafa's Picks while tagged.
  Each tab holds up to 8 products overall and up to 8 per top-level category.
- When a product has no main photo, its first visible variant photo is shown.
- Styles and script are in `look/look_home.xml` and `look/look_home_end.xml`, apart from the page so that the
  website search never shows them (`page.js` is a readable copy of the script).

Shop The Look shows fixed variants (the ones in the photo), listed with their
marker positions in the `look` line of `page.xml`. Changing the photo
(`shop-the-look-living-2.webp`, and its `-small` copy for phones) means changing that line too. Prices, stock and
sizes are read live.

Photos: the page uses the `.webp` copies (quality 72 to 74; phone 1000 px wide, desktop banners 1920 px, Shop The Look
1500 px); the `.jpg` files are the originals. The first banner slide carries `loading="eager" fetchpriority="high"`,
because Odoo marks every other picture as lazy. Move it along when the slides change order.
