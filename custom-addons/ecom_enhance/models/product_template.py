from odoo import models, fields, api
from odoo.http import request

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _get_combination_info(self, combination=False, product_id=False, add_qty=1, pricelist=False, parent_combination=False, only_template=False, **kwargs):
        """ Overriding to block hidden variants AND swap prices for custom strikethrough logic """
        res = super(ProductTemplate, self)._get_combination_info(
            combination=combination, product_id=product_id, add_qty=add_qty, 
            pricelist=pricelist, parent_combination=parent_combination, only_template=only_template, **kwargs
        )
        
        # 1. SECURITY LOGIC: Block hidden variants from add-to-cart
        if self.env.context.get('website_id') and res.get('product_id'):
            product = self.env['product.product'].sudo().browse(res['product_id'])
            if product.website_hidden:
                res.update({
                    'prevent_zero_price_sale': True,
                    'is_combination_possible': False,
                })

        # 2. PRICING LOGIC: Swap frontend display prices with unit_price and unit_price_bd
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
        default=50.0,  
        help="Price charged for a swatch of this specific fabric."
    )

    sample_product_id = fields.Many2one(
        'product.product',
        string="Linked Sample Product",
        help="Select the generic 'Fabric Swatch' product used for cart additions."
    )

    show_sample_button = fields.Boolean(
        compute='_compute_show_sample_button',
        string="Show Sample Button"
    )

    @api.depends('allow_sample', 'product_variant_ids', 'product_variant_ids.qty_available')
    def _compute_show_sample_button(self):
        for template in self:
            variant = template.product_variant_id
            has_stock = variant and variant.sudo().qty_available > 0
            template.show_sample_button = bool(template.allow_sample and has_stock)
    
    def get_ecom_virtual_cards(self):
        """
        Inspects attribute lines marked to show separately on eCommerce.
        Returns virtual cards per value, picking ONLY non-hidden variants.
        """
        self.ensure_one()
        if len(self.product_variant_ids) <= 1:
            return [self]

        separate_lines = self.attribute_line_ids.filtered(
            lambda l: getattr(l, 'show_separately_on_ecom', False) or getattr(l.attribute_id, 'show_separately_on_ecom', False)
        )
        if not separate_lines:
            separate_lines = self.attribute_line_ids[:1]

        cards = []
        for line in separate_lines:
            for val in line.value_ids:
                # Find matching variants for this value where website_hidden is False
                matching_variants = self.product_variant_ids.filtered(
                    lambda v: val in v.product_template_attribute_value_ids.product_attribute_value_id
                    and not getattr(v, 'website_hidden', False)
                )

                if not matching_variants:
                    continue  # Skip this attribute value if all matching variants are hidden

                variant = matching_variants[0]
                cards.append(VirtualProductCard(
                    template=self,
                    variant=variant,
                    name=f"{self.name} ({val.name})",
                    attribute_value=val
                ))

        return cards if cards else [self]
    

class VirtualProductCard:
    """A proxy object that mimics an Odoo product.template recordset for QWeb rendering."""
    
    def __init__(self, template, variant, name, attribute_value):
        self._is_virtual = True
        self.template = template
        self.variant = variant
        self._virtual_name = name
        self.attribute_value = attribute_value

    def __len__(self):
        return 1

    def __bool__(self):
        return True

    def __iter__(self):
        yield self

    def sudo(self, **kwargs):
        return self

    def with_context(self, **kwargs):
        return self

    def _get_image_holder(self):
        """Returns the specific variant record instead of the parent template for images."""
        return self.variant if self.variant else self.template

    @property
    def id(self):
        return self.template.id

    @property
    def name(self):
        return self._virtual_name
        
    @property
    def display_name(self):
        return self._virtual_name

    @property
    def website_url(self):
        """Generates URL with ?select_variant=ID and #attr= hash for instant server-side pre-selection."""
        base_url = self.template.website_url
        target_variant = self.variant
        
        if not target_variant and self.attribute_value:
            target_variant = self.template.product_variant_ids.filtered(
                lambda v: self.attribute_value in v.product_template_attribute_value_ids.product_attribute_value_id
                and not getattr(v, 'website_hidden', False)
            )[:1]

        if target_variant:
            ptav_ids = target_variant.product_template_attribute_value_ids.ids
            if ptav_ids:
                attr_hash = ",".join(map(str, ptav_ids))
                base_url = base_url.split('#')[0]
                separator = "&" if "?" in base_url else "?"
                return f"{base_url}{separator}select_variant={target_variant.id}#attr={attr_hash}"

        return base_url

    def _get_possible_variants(self, parent_combination=False):
        """Filters out hidden variants and prioritizes the session-selected virtual card variant."""
        variants = super(ProductTemplate, self)._get_possible_variants(parent_combination)
        if self.env.context.get('website_id'):
            variants = variants.filtered(lambda v: not v.website_hidden)
            
            # Prioritize preferred variant from session if clicking a virtual card
            try:
                if request and hasattr(request, 'session'):
                    pref_id = request.session.get(f'preferred_variant_{self.id}')
                    if pref_id:
                        pref_var = variants.filtered(lambda v: v.id == pref_id)
                        if pref_var:
                            variants = pref_var + (variants - pref_var)
            except Exception:
                pass
                
        return variants

    def __getattr__(self, attr):
        if attr == '_name':
            return self.template._name
        if attr in ['image_1920', 'image_1024', 'image_512', 'image_256', 'image_128']:
            return getattr(self.variant if (self.variant and getattr(self.variant, attr, False)) else self.template, attr)
        return getattr(self.template, attr)

    def __getitem__(self, key):
        if key in ['name', 'display_name']:
            return self._virtual_name
        if key == 'website_url':
            return self.website_url
        if key in ['image_1920', 'image_1024', 'image_512', 'image_256', 'image_128']:
            val = getattr(self.variant if self.variant else self.template, key, None)
            return val if val else self.template[key]
        return self.template[key]