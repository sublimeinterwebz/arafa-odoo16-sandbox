from odoo import models
from odoo.osv import expression

from .product_template import HOME_TAG_NAMES


class Website(models.Model):
    _inherit = 'website'

    def _arafa_home_categories(self, limit=12):
        """Top-level eCommerce categories for the homepage carousel."""
        return self.env['product.public.category'].search(
            expression.AND([self.website_domain(), [('parent_id', '=', False)]]),
            limit=limit,
        )

    def _arafa_tag(self, key):
        return self.env['product.tag'].sudo().search(
            [('name', '=ilike', HOME_TAG_NAMES[key])], limit=1)

    def _arafa_home_products(self, key, limit=8):
        """Published products for a homepage section.

        best / picks / look: products carrying the matching tag. best and picks
        fall back to the shop's featured order when nobody has tagged products
        yet, so the homepage never shows an empty grid.
        new: newest published products.
        """
        Product = self.env['product.template']
        domain = expression.AND([
            self.sale_product_domain(),
            [('is_published', '=', True)],
        ])
        if key == 'new':
            return Product.search(domain, order='create_date desc, id desc', limit=limit)
        tag = self._arafa_tag(key)
        products = Product
        if tag:
            products = Product.search(
                expression.AND([domain, [('product_tag_ids', 'in', tag.ids)]]),
                order='website_sequence, id', limit=limit)
        if not products and key != 'look':
            products = Product.search(domain, order='website_sequence, id', limit=limit)
        return products
