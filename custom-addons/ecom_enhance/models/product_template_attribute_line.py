from odoo import models, fields

class ProductTemplateAttributeLine(models.Model):
    _inherit = 'product.template.attribute.line'

    show_separately_on_ecom = fields.Boolean(
        string="Show Separately on eCommerce",
        default=False,
        help="If checked, each value of this attribute will appear as a separate standalone product card in the eCommerce shop."
    )
    