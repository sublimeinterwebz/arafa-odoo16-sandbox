from odoo import models, fields

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    bar_gen = fields.Boolean(
        string="Generated Barcode",
        default=False,
        help="Set true if lot barcode is mostly system generated for this product and isn't normally recieved encoded."
    )
