from odoo import models, fields, api 

class ProductProduct(models.Model):
    super_model = 'product.product'
    _inherit = 'product.product'

    website_hidden = fields.Boolean(
        string="Hide on E-commerce", 
        default=False,
        help="If checked, this specific variant will not be visible or selectable on the website."
    )

    variant_image_ids = fields.One2many(
        'product.image', 
        'product_variant_id', 
        string="Variant Media"
    )

    def _get_images(self):
        """
        Overrides the core image fetcher so Odoo's native controller 
        and JS recognize the variant's specific images.
        """
        self.ensure_one()
        images = [self]
        
        if self.variant_image_ids:
            images += list(self.variant_image_ids)
            
        return images


