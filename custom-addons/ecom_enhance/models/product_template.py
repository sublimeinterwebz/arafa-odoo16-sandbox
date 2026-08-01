from odoo import models, fields, api

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _get_combination_info(self, combination=False, product_id=False, add_qty=1, pricelist=False, parent_combination=False, only_template=False, **kwargs):
        """ Overriding to block hidden variants AND swap prices for custom strikethrough logic """
        res = super(ProductTemplate, self)._get_combination_info(
            combination=combination, product_id=product_id, add_qty=add_qty, 
            pricelist=pricelist, parent_combination=parent_combination, only_template=only_template, **kwargs
        )
        
        # 1. YOUR ORIGINAL SECURITY LOGIC: Block hidden variants from add-to-cart
        if self.env.context.get('website_id') and res.get('product_id'):
            product = self.env['product.product'].sudo().browse(res['product_id'])
            if product.website_hidden:
                res.update({
                    'prevent_zero_price_sale': True,
                    'is_combination_possible': False,
                })

        # 2. NEW PRICING LOGIC: Swap frontend display prices with unit_price and unit_price_bd
        if res.get('product_id'):
            target = self.env['product.product'].sudo().browse(res['product_id'])
        else:
            target = self

        # Safely retrieve custom values, fallback to standard prices if fields are empty
        custom_price = getattr(target, 'unit_price', res['price'])
        custom_list_price = getattr(target, 'unit_price_bd', res['list_price'])

        res['price'] = custom_price
        res['list_price'] = custom_list_price

        # Force Odoo's native strikethrough engine to evaluate
        if custom_list_price > custom_price:
            res['has_discounted_price'] = True
        else:
            res['has_discounted_price'] = False

        return res

    def _get_possible_variants(self, parent_combination=False):
        """ Filters out hidden variants from standard backend logic pools """
        variants = super(ProductTemplate, self)._get_possible_variants(parent_combination)
        if self.env.context.get('website_id'):
            variants = variants.filtered(lambda v: not v.website_hidden)
        return variants

    def _get_possible_variants_by_attributes(self):
        variant_attribute_lines = super(ProductTemplate, self)._get_possible_variants_by_attributes()
        if not self.env.context.get('website_id'):
            return variant_attribute_lines

        # Filter out hidden variants
        hidden_variant_ids = self.product_variant_ids.filtered(lambda v: v.website_hidden).ids
        
        for line in variant_attribute_lines:
            # Remove the attribute value if it points to a hidden variant
            line['attribute_values'] = line['attribute_values'].filtered(
                lambda val: not any(v.id in hidden_variant_ids for v in val.product_ids)
            )
            
        return [line for line in variant_attribute_lines if line['attribute_values']]


    allow_sample = fields.Boolean(
        string="Allow Sample Ordering", 
        default=False,
        help="Check this to allow customers to order swatches/samples of this fabric."
    )

    sample_price = fields.Float(
        string="Sample Price", 
        default=50.0,  # Set your default swatch price here
        help="Price charged for a swatch of this specific fabric."
    )

    sample_product_id = fields.Many2one(
        'product.product',
        string="Linked Sample Product",
        help="Select the generic 'Fabric Swatch' product used for cart additions."
    )

    # Secure computed field to bypass public user permission restrictions (like mrp.bom)
    show_sample_button = fields.Boolean(
        compute='_compute_show_sample_button',
        string="Show Sample Button"
    )

    @api.depends('allow_sample', 'product_variant_ids', 'product_variant_ids.qty_available')
    def _compute_show_sample_button(self):
        for template in self:
            # .sudo() prevents any 403 Access Errors for public website visitors
            variant = template.product_variant_id
            has_stock = variant and variant.sudo().qty_available > 0
            template.show_sample_button = bool(template.allow_sample and has_stock)
