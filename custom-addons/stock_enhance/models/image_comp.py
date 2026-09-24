

from odoo import models, api
from odoo.tools import image_process

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # If a master image is uploaded, explicitly generate a compressed image_1024
            if vals.get('image_1920') and not vals.get('image_1024'):
                vals['image_1024'] = image_process(
                    vals['image_1920'], 
                    size=(1024, 1024), 
                    quality=80
                )
        return super().create(vals_list)

    def write(self, vals):
        # Generate custom image_1024 when image_1920 changes
        if vals.get('image_1920') and 'image_1024' not in vals:
            vals['image_1024'] = image_process(
                vals['image_1920'], 
                size=(1024, 1024), 
                quality=80
            )
        return super().write(vals)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('image_variant_1920') and not vals.get('image_variant_1024'):
                vals['image_variant_1024'] = image_process(
                    vals['image_variant_1920'], 
                    size=(1024, 1024), 
                    quality=80
                )
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('image_variant_1920') and 'image_variant_1024' not in vals:
            vals['image_variant_1024'] = image_process(
                vals['image_variant_1920'], 
                size=(1024, 1024), 
                quality=80
            )
        return super().write(vals)