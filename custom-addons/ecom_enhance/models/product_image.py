import base64
from odoo import models, fields, api

class ProductImage(models.Model):
    _inherit = 'product.image'

    image_size_str = fields.Char(string="Image Size", compute='_compute_image_size', store=True)

    @api.depends('image_1920')
    def _compute_image_size(self):
        for record in self:
            if record.image_1920:
                try:
                    binary_data = base64.b64decode(record.image_1920)
                    size_kb = len(binary_data) / 1024.0
                    if size_kb >= 1024:
                        record.image_size_str = f"{size_kb / 1024.0:.2f} MB"
                    else:
                        record.image_size_str = f"{size_kb:.2f} KB"
                except Exception:
                    record.image_size_str = "0 KB"
            else:
                record.image_size_str = "0 KB"