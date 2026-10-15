from odoo import models, fields, api
import random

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
        string="AllowSample Ordering", 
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

    # Secure computed field to bypass public user permission restrictions (like mrp.bom)
    show_sample_button = fields.Boolean(
        compute='_compute_show_sample_button',
        string="Show Sample Button"
    )

    ecomm_description = fields.Html(
        string="eCommerce Description",
        translate=True,
        sanitize_attributes=False,
        help="Custom description displayed on the website product page."
    )

    @api.depends('allow_sample', 'product_variant_ids', 'product_variant_ids.qty_available')
    def _compute_show_sample_button(self):
        for template in self:
            variant = template.product_variant_id
            has_stock = variant and variant.sudo().qty_available > 0
            template.show_sample_button = bool(template.allow_sample and has_stock)

    def get_ecom_virtual_cards(self):
        """ Inspects attribute lines marked to show separately on ecom, fetching ONLY non-hidden variants. """
        self.ensure_one()
        separate_lines = self.attribute_line_ids.filtered(lambda l: l.show_separately_on_ecom)
        
        if not separate_lines:
            return [self]
        
        cards = []
        line = separate_lines[0]
        attribute_name = line.attribute_id.name
        
        for val in line.value_ids:
            # MODIFIED: Only fetch variants where website_hidden is False
            variant = self.product_variant_ids.filtered(
                lambda v: val in v.product_template_attribute_value_ids.product_attribute_value_id
                and not getattr(v, 'website_hidden', False)
            )
            if not variant:
                continue
            cards.append(VirtualProductCard(
                template=self,
                variant=variant[:1],
                name=f"{self.name} - {val.name}",
                attribute_value=val,
                url_params=f"&amp;attrib={val.id}"
            ))
            
        return cards


    @api.model
    def get_random_virtual_carousel_items(self, limit=12, category_id=None, tag_id=None):
        """Fetch random items filtered optionally by category and tag."""
        domain = [('website_published', '=', True)]
        
        if category_id and str(category_id) not in ['None', '']:
            try:
                domain.append(('public_categ_ids', 'in', [int(category_id)]))
            except (ValueError, TypeError):
                pass

        if tag_id and str(tag_id) not in ['None', '']:
            try:
                tag_field = 'public_tag_ids' if 'public_tag_ids' in self._fields else 'product_tag_ids'
                if tag_field in self._fields:
                    domain.append((tag_field, 'in', [int(tag_id)]))
            except (ValueError, TypeError):
                pass
        
        templates = self.search(domain)
        if not templates:
            return []
        
        sample_size = min(len(templates), limit * 2)
        selected_templates = random.sample(list(templates), sample_size)
        
        website = self.env['website'].get_current_website()
        pricelist = website.get_current_pricelist()
        currency = website.currency_id

        all_cards = []
        for tmpl in selected_templates:
            cards = tmpl.get_ecom_virtual_cards() if hasattr(tmpl, 'get_ecom_virtual_cards') else [tmpl]
            if not cards:
                cards = [tmpl]
            
            for card in cards:
                is_virtual = getattr(card, '_is_virtual', False)
                
                if is_virtual:
                    variant = getattr(card, 'variant', None)
                    template = getattr(card, 'template', tmpl)
                    target_rec = variant if variant else template
                    
                    if variant and getattr(variant, 'image_512', False):
                        img_url = f"/web/image/product.product/{variant.id}/image_512"
                    elif variant and getattr(variant, 'image_1920', False):
                        img_url = f"/web/image/product.product/{variant.id}/image_1920"
                    elif template and getattr(template, 'image_512', False):
                        img_url = f"/web/image/product.template/{template.id}/image_512"
                    elif template and getattr(template, 'image_1920', False):
                        img_url = f"/web/image/product.template/{template.id}/image_1920"
                    elif template and template.product_variant_id and getattr(template.product_variant_id, 'image_512', False):
                        img_url = f"/web/image/product.product/{template.product_variant_id.id}/image_512"
                    else:
                        img_url = f"/web/image/product.template/{template.id}/image_1920"
                else:
                    is_variant = getattr(card, '_name', '') == 'product.product'
                    target_rec = card
                    
                    if is_variant:
                        if getattr(card, 'image_512', False):
                            img_url = f"/web/image/product.product/{card.id}/image_512"
                        elif getattr(card, 'image_1920', False):
                            img_url = f"/web/image/product.product/{card.id}/image_1920"
                        elif card.product_tmpl_id and getattr(card.product_tmpl_id, 'image_512', False):
                            img_url = f"/web/image/product.template/{card.product_tmpl_id.id}/image_512"
                        else:
                            img_url = f"/web/image/product.product/{card.id}/image_1920"
                    else:
                        if getattr(card, 'image_512', False):
                            img_url = f"/web/image/product.template/{card.id}/image_512"
                        elif getattr(card, 'image_1920', False):
                            img_url = f"/web/image/product.template/{card.id}/image_1920"
                        elif card.product_variant_id and getattr(card.product_variant_id, 'image_512', False):
                            img_url = f"/web/image/product.product/{card.product_variant_id.id}/image_512"
                        else:
                            img_url = f"/web/image/product.template/{card.id}/image_1920"

                # Price and discount resolution
                price = 0.0
                list_price = 0.0
                has_discount = False

                try:
                    base_tmpl = target_rec.product_tmpl_id if target_rec._name == 'product.product' else target_rec
                    prod_id = target_rec.id if target_rec._name == 'product.product' else False

                    if base_tmpl and hasattr(base_tmpl, '_get_combination_info'):
                        combo = base_tmpl._get_combination_info(product_id=prod_id, pricelist=pricelist)
                        price = combo.get('price', 0.0)
                        list_price = combo.get('list_price', 0.0)
                        has_discount = combo.get('has_discount', False) or (list_price > price)
                    else:
                        price = pricelist._get_product_price(target_rec, 1.0) if pricelist else getattr(target_rec, 'lst_price', 0.0)
                        list_price = getattr(target_rec, 'lst_price', 0.0)
                        has_discount = list_price > price
                except Exception:
                    price = getattr(target_rec, 'lst_price', 0.0)
                    list_price = price
                    has_discount = False

                if hasattr(target_rec, 'product_discount') and target_rec.product_discount:
                    has_discount = True

                card_url = getattr(card, 'website_url', False)
                rec_url = target_rec.website_url if target_rec and hasattr(target_rec, 'website_url') else False
                tmpl_url = tmpl.website_url if tmpl and hasattr(tmpl, 'website_url') else False
                final_url = card_url or rec_url or tmpl_url or '/shop'

                all_cards.append({
                    'url': final_url,
                    'name': getattr(card, 'display_name', target_rec.name),
                    'image_url': img_url,
                    'price': price,
                    'list_price': list_price,
                    'has_discount': has_discount,
                    'currency': currency,
                })

        random.shuffle(all_cards)
        return all_cards[:limit]
    

    @api.model
    def get_carousel_filter_options(self):
        """Fetch categories and tags for website builder customizer sidebar."""
        categories = self.env['product.public.category'].search([]).read(['id', 'name'])
        tags = []
        tag_model = 'product.tag' if 'product.tag' in self.env else ('product.public.tag' if 'product.public.tag' in self.env else False)
        if tag_model:
            tags = self.env[tag_model].search([]).read(['id', 'name'])
        return {'categories': categories, 'tags': tags}

#=====================Milestone#==========================================================================================

    @api.model
    def get_random_virtual_carousel_items_old(self, limit=12, category_id=None):
        """Fetch random items and correctly resolve variant combination pricing and discounts."""
        domain = [('website_published', '=', True)]
        if category_id:
            domain.append(('public_categ_ids', 'in', [int(category_id)]))
        
        templates = self.search(domain)
        if not templates:
            return []
        
        sample_size = min(len(templates), limit * 2)
        selected_templates = random.sample(list(templates), sample_size)
        
        website = self.env['website'].get_current_website()
        pricelist = website.get_current_pricelist()
        currency = website.currency_id

        all_cards = []
        for tmpl in selected_templates:
            cards = tmpl.get_ecom_virtual_cards() if hasattr(tmpl, 'get_ecom_virtual_cards') else [tmpl]
            if not cards:
                cards = [tmpl]
            
            for card in cards:
                is_virtual = getattr(card, '_is_virtual', False)
                
                if is_virtual:
                    variant = getattr(card, 'variant', None)
                    template = getattr(card, 'template', tmpl)
                    target_rec = variant if variant else template
                    
                    if variant and getattr(variant, 'image_512', False):
                        img_url = f"/web/image/product.product/{variant.id}/image_512"
                    elif variant and getattr(variant, 'image_1920', False):
                        img_url = f"/web/image/product.product/{variant.id}/image_1920"
                    elif template and getattr(template, 'image_512', False):
                        img_url = f"/web/image/product.template/{template.id}/image_512"
                    elif template and getattr(template, 'image_1920', False):
                        img_url = f"/web/image/product.template/{template.id}/image_1920"
                    elif template and template.product_variant_id and getattr(template.product_variant_id, 'image_512', False):
                        img_url = f"/web/image/product.product/{template.product_variant_id.id}/image_512"
                    else:
                        img_url = f"/web/image/product.template/{template.id}/image_1920"
                else:
                    is_variant = getattr(card, '_name', '') == 'product.product'
                    target_rec = card
                    
                    if is_variant:
                        if getattr(card, 'image_512', False):
                            img_url = f"/web/image/product.product/{card.id}/image_512"
                        elif getattr(card, 'image_1920', False):
                            img_url = f"/web/image/product.product/{card.id}/image_1920"
                        elif card.product_tmpl_id and getattr(card.product_tmpl_id, 'image_512', False):
                            img_url = f"/web/image/product.template/{card.product_tmpl_id.id}/image_512"
                        else:
                            img_url = f"/web/image/product.product/{card.id}/image_1920"
                    else:
                        if getattr(card, 'image_512', False):
                            img_url = f"/web/image/product.template/{card.id}/image_512"
                        elif getattr(card, 'image_1920', False):
                            img_url = f"/web/image/product.template/{card.id}/image_1920"
                        elif card.product_variant_id and getattr(card.product_variant_id, 'image_512', False):
                            img_url = f"/web/image/product.product/{card.product_variant_id.id}/image_512"
                        else:
                            img_url = f"/web/image/product.template/{card.id}/image_1920"

                # Proper combination pricing for variants and templates
                price = 0.0
                list_price = 0.0
                has_discount = False

                try:
                    # Identify base template and product_id for combination info lookup
                    base_tmpl = target_rec.product_tmpl_id if target_rec._name == 'product.product' else target_rec
                    prod_id = target_rec.id if target_rec._name == 'product.product' else False

                    if base_tmpl and hasattr(base_tmpl, '_get_combination_info'):
                        combo = base_tmpl._get_combination_info(product_id=prod_id, pricelist=pricelist)
                        price = combo.get('price', 0.0)
                        list_price = combo.get('list_price', 0.0)
                        has_discount = combo.get('has_discount', False) or (list_price > price)
                    else:
                        price = pricelist._get_product_price(target_rec, 1.0) if pricelist else getattr(target_rec, 'lst_price', 0.0)
                        list_price = getattr(target_rec, 'lst_price', 0.0)
                        has_discount = list_price > price
                except Exception:
                    price = getattr(target_rec, 'lst_price', 0.0)
                    list_price = price
                    has_discount = False

                if hasattr(target_rec, 'product_discount') and target_rec.product_discount:
                    has_discount = True

                card_url = getattr(card, 'website_url', False)
                rec_url = target_rec.website_url if target_rec and hasattr(target_rec, 'website_url') else False
                tmpl_url = tmpl.website_url if tmpl and hasattr(tmpl, 'website_url') else False
                final_url = card_url or rec_url or tmpl_url or '/shop'

                all_cards.append({
                    'url': final_url,
                    'name': getattr(card, 'display_name', target_rec.name),
                    'image_url': img_url,
                    'price': price,
                    'list_price': list_price,
                    'has_discount': has_discount,
                    'currency': currency,
                })

        random.shuffle(all_cards)
        return all_cards[:limit]
    
#===============================================================================================    

class VirtualProductCard:
    """ A proxy object that perfectly mimics an Odoo product.template recordset for QWeb rendering. """
    
    def __init__(self, template, variant, name, attribute_value, url_params):
        self._is_virtual = True
        self.template = template
        self.variant = variant
        self._virtual_name = name
        self.attribute_value = attribute_value
        self.url_params = url_params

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
        """ Returns the specific variant record instead of the parent template for images. """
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
        """ Generates URL with ?v=ID for server pre-rendering AND #attr= hash for JS. """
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
                return f"{base_url}{separator}v={target_variant.id}#attr={attr_hash}"

        return base_url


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

    