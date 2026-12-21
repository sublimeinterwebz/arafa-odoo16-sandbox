{
    'name': 'Arafa Website Design',
    'author': 'Sherif Arafa',
    'version': '16.0.1.0.0',
    'category': 'Website',
    'summary': 'Benzion Arafa storefront design: colours, type, header, footer, '
               'shop, product page, cart and a new homepage built from the Stitch design',
    'description': """
Applies the Benzion Arafa storefront design (from the Google Stitch screens and
the clickable prototype) to the Odoo 16 website.

* Design tokens: ivory and umber palette, Playfair Display + Raleway, lining figures.
* Restyles header, footer, shop grid, product page, cart and checkout steps
  (styling only, no change to cart, checkout or payment behaviour).
* New homepage at /arafa-home (hero, category carousel, collections, Shop the Look,
  heritage, assurance strip). Set it as the homepage from Website > Settings >
  Homepage URL when ready.
* Hero, heritage and assurance blocks are also available as drag-and-drop snippets.
""",
    'depends': ['website_sale', 'ecom_enhance'],
    'data': [
        'views/layout.xml',
        'views/snippets.xml',
        'views/home_sections.xml',
        'views/home_page.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'arafa_website_design/static/src/scss/arafa_tokens.scss',
            'arafa_website_design/static/src/scss/arafa_base.scss',
            'arafa_website_design/static/src/scss/arafa_home.scss',
            'arafa_website_design/static/src/scss/arafa_shop.scss',
            'arafa_website_design/static/src/js/arafa_home.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
