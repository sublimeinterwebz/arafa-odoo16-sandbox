from odoo import models, fields, api, _


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    lot_bar_gen = fields.Boolean(
        string="Generated Barcode",
        default=False,
        help="Set true if lot barcode is mostly system generated for this product and isn't normally recieved encoded."
    )

    product_bar_gen  = fields.Boolean(
        string="Local Barcode",
        default=False,
        help="Set true if product does not have a GTIN barcode,also set to true auto generate local barcode(s) for exisiting variants with null barcode."
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,  # Set default to the current company
    )

    @api.model_create_multi
    def create(self, vals_list):
        # Set company_id for each record in the list if missing
        for vals in vals_list:
            if 'company_id' not in vals:
                vals['company_id'] = self.env.company.id
        
        templates = super(ProductTemplate, self).create(vals_list)
        
        # Trigger barcode generation if the flag is True on creation
        for template in templates:
            if template.product_bar_gen:
                template._generate_local_barcodes()
        return templates

    def write(self, vals):
        # Ensure company logic remains for updates
        if 'company_id' not in vals and not self.company_id:
            vals['company_id'] = self.env.company.id
            
        res = super(ProductTemplate, self).write(vals)

        # Trigger barcodes if field is toggled to True
        if vals.get('product_bar_gen'):
            self._generate_local_barcodes()
        return res

    def _generate_local_barcodes(self):
        """Helper to fill empty barcodes using the numeric sequence"""
        for template in self:
            # Filters for variants where barcode is False or empty string
            variants = template.product_variant_ids.filtered(lambda v: not v.barcode)
            for variant in variants:
                variant.barcode = self.env['ir.sequence'].next_by_code('product.local.barcode')
    
    # We redefine the field to remove the inverse method that often 
    # pushes variant images back to the template.
    image_1920 = fields.Image("Image", compute=False, inverse=False, store=True)
    

class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model_create_multi
    def create(self, vals_list):
        # Handle new variants added to an existing template (e.g., adding a new color)
        products = super(ProductProduct, self).create(vals_list)
        for product in products:
            if product.product_tmpl_id.product_bar_gen and not product.barcode:
                product.barcode = self.env['ir.sequence'].next_by_code('product.local.barcode')
        return products
    
    # On the variant, we override the compute method so it ONLY looks
    # at 'image_variant_1920' and ignores 'product_tmpl_id.image_1920'.
    @api.depends('image_variant_1920')
    def _compute_image_1920(self):
        for record in self:
            record.image_1920 = record.image_variant_1920

    # We also override the inverse method to ensure that saving an image
    # on the variant form ONLY writes to the variant field.
    def _set_image_1920(self):
        for record in self:
            record.image_variant_1920 = record.image_1920

    def action_open_product_template(self):
        self.ensure_one()
        if not self.product_tmpl_id:
            return False
        view_id = self.env.ref('product.product_template_only_form_view').id
        return {
            'type': 'ir.actions.act_window',
            'name': _('Product Template'),
            'res_model': 'product.template',
            'view_mode': 'form',
            'view_id': view_id,
            'views': [(view_id, 'form')],
            'res_id': self.product_tmpl_id.id,
            'target': 'current',
        }
