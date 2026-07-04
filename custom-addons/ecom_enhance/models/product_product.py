from odoo import models, fields

class ProductProduct(models.Model):
    super_model = 'product.product'
    _inherit = 'product.product'

    website_hidden = fields.Boolean(
        string="Hide on E-commerce", 
        default=False,
        help="If checked, this specific variant will not be visible or selectable on the website."
    )
    