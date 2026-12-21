from odoo import models

# Fallback pictures (from the Stitch design) for categories with no image yet,
# matched on words in the category name.
_FALLBACK_IMAGES = [
    (('carpet', 'rug', 'kilim'), 'cat-carpets.jpg'),
    (('upholster', 'fabric'), 'cat-upholstery.jpg'),
    (('curtain', 'drape', 'sheer', 'blackout'), 'cat-curtains.jpg'),
    (('bed', 'bath', 'linen', 'towel'), 'cat-bed-bath.jpg'),
    (('cook', 'dine', 'dining', 'kitchen', 'table'), 'cat-cook-dine.jpg'),
]


class ProductPublicCategory(models.Model):
    _inherit = 'product.public.category'

    def _arafa_card_image_url(self):
        self.ensure_one()
        if self.image_1920:
            return '/web/image/product.public.category/%s/image_512' % self.id
        name = (self.with_context(lang='en_US').name or '').lower()
        for words, image in _FALLBACK_IMAGES:
            if any(word in name for word in words):
                return '/arafa_website_design/static/src/img/%s' % image
        return False
