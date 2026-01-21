import logging
import sys
import base64
from odoo import models, api
from odoo.tools import image_process

_logger = logging.getLogger(__name__)

def safe_compress_helper(value, source_name):
    """Attempt to compress; if file is corrupted/partial, skip to avoid User Error."""
    if not value:
        return value
    
    try:
        # Check if we can actually decode it before processing
        # This prevents the "Could not be decoded" User Error
        orig_size = sys.getsizeof(value) / 1024 / 1024
        compressed_value = image_process(value, size=(1024, 1024), quality=80)
        
        new_size = sys.getsizeof(compressed_value) / 1024 / 1024
        _logger.info("COMPRESSION SUCCESS: %s (%.2fMB -> %.2fMB)", source_name, orig_size, new_size)
        return compressed_value
    except Exception as e:
        # If decoding fails, we log it but DON'T throw a User Error
        _logger.warning("COMPRESSION SKIPPED: %s received invalid/partial data. Error: %s", source_name, str(e))
        return value

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('image_1920'):
                vals['image_1920'] = safe_compress_helper(vals['image_1920'], 'Template Image')
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('image_1920'):
            vals['image_1920'] = safe_compress_helper(vals['image_1920'], 'Template Image')
        return super().write(vals)

class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('image_variant_1920'):
                vals['image_variant_1920'] = safe_compress_helper(vals['image_variant_1920'], 'Variant Image')
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('image_variant_1920'):
            vals['image_variant_1920'] = safe_compress_helper(vals['image_variant_1920'], 'Variant Image')
        return super().write(vals)