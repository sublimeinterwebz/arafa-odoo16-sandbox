# New homepage built with the website editor (no module)

`page.xml` is the full view of the `/arafa-home` page on staging. It needs no
installed module beyond `ecom_enhance`, which the server already has.

- To install it by hand: create a page at `/arafa-home`, open Site > HTML/CSS
  Editor, and paste `page.xml`, replacing each `{{img:name.jpg}}` with the URL of
  the uploaded picture.
- Hero, categories, heritage and assurance are editable blocks.
- Products and prices are read from the shop. Tag products "Best Seller", "New Arrival",
  "Arafa's Pick" or "Shop the Look" to choose them; otherwise the shop order is used.
  Each tab holds up to 8 products overall and up to 8 per top-level category.
- When a product has no main photo, its first visible variant photo is shown.
- Styles and scripts apply to this page only. The script avoids `<`, `>` and `&`
  so the XML editor keeps it intact (`page.js` is a readable copy).

Shop The Look shows fixed variants (the ones in the photo), listed with their
marker positions in the `look` line of `page.xml`. Changing the photo
(`shop-the-look-living.jpg`) means changing that line too. Prices, stock and
sizes are read live.
