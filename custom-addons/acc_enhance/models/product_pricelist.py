from odoo import models, fields

class ProductPricelist(models.Model):
    _inherit = 'product.pricelist'

    # ensure new pricelists default to the active company
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company.id,
    )
