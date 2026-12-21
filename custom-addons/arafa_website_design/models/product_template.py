from odoo import models

# Product tags that feature products in the homepage sections.
HOME_TAG_NAMES = {
    'best': 'Best Seller',
    'picks': "Arafa's Pick",
    'look': 'Shop the Look',
}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _arafa_top_categ_ids(self):
        """Space separated ids of the top-level eCommerce categories this
        product sits in, used by the homepage category chips."""
        self.ensure_one()
        top_ids = {
            int(categ.parent_path.split('/')[0])
            for categ in self.public_categ_ids if categ.parent_path
        }
        return ' '.join(str(i) for i in sorted(top_ids))

    def _arafa_card_prices(self):
        """(price, compare_price) for homepage cards, using the same eCommerce
        price and discount as the shop grid (ecom_enhance)."""
        self.ensure_one()
        price = self._get_ecom_card_price()
        discount = self.ecommerce_discount or 0.0
        if discount > 0:
            return price * (1.0 - discount / 100.0), price
        return price, False

    def _arafa_card_spec(self):
        """Short second line under the product name: its first eCommerce
        category."""
        self.ensure_one()
        return self.public_categ_ids[:1].name or ''

    def _arafa_price_unit(self):
        """Unit shown after the price ('/ m') for products not sold by the
        unit, such as fabric by the meter or carpet by the square meter."""
        self.ensure_one()
        uom = self.uom_id
        if uom and uom.category_id and uom.category_id != self.env.ref('uom.product_uom_categ_unit', False):
            return uom.name
        return ''
