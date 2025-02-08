from odoo import models, fields, api

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    bar_gen = fields.Boolean(
        string="Generated Barcode",
        default=False,
        help="Set true if lot barcode is mostly system generated for this product and isn't normally recieved encoded."
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,  # Set default to the current company
    )

    @api.model
    def create(self, vals):
        # Set the company_id to the current user's company if not provided
        if 'company_id' not in vals:
            vals['company_id'] = self.env.company.id
        return super(ProductTemplate, self).create(vals)

    def write(self, vals):
        # Ensure the company_id is set correctly when updating
        if 'company_id' not in vals:
            vals['company_id'] = self.env.company.id
        return super(ProductTemplate, self).write(vals)

class ProductProduct(models.Model):
    _inherit = 'product.product'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,  # Set default to the current company
    )

    @api.model
    def create(self, vals):
        # Set the company_id to the current user's company if not provided
        if 'company_id' not in vals:
            vals['company_id'] = self.env.company.id
        return super(ProductProduct, self).create(vals)

    def write(self, vals):
        # Ensure the company_id is set correctly when updating
        if 'company_id' not in vals:
            vals['company_id'] = self.env.company.id
        return super(ProductProduct, self).write(vals)