import re
import base64
from odoo import http
from odoo.http import request, route
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.addons.website_sale.controllers.main import TableCompute
from werkzeug.datastructures import ImmutableMultiDict

class WebsiteSaleCustom(WebsiteSale):

    def _get_product_variant_id(self, product_template, product_id, combination, **kwargs):
        # Fallback if a hidden variant ID is forced in the request parameters 
        variant_id = super(WebsiteSaleCustom, self)._get_product_variant_id(product_template, product_id, combination, **kwargs)
        if variant_id:
            product = request.env['product.product'].sudo().browse(variant_id)
            if product.website_hidden:
                # Fallback to the first available non-hidden variant
                valid_variant = product_template.product_variant_ids.filtered(lambda v: not v.website_hidden)
                return valid_variant[0].id if valid_variant else False
        return variant_id
    

    # 1. Handle standard rendering and defaults
    def _get_country_related_render_values(self, kw, render_values):
        res = super()._get_country_related_render_values(kw, render_values)
        
        allowed_ids_str = request.env['ir.config_parameter'].sudo().get_param('website.allowed_country_ids_str', '')
        default_id = request.env['ir.config_parameter'].sudo().get_param('website.website_default_country_id')
        
        allowed_ids = []
        if allowed_ids_str:
            clean_str = allowed_ids_str.replace('[', '').replace(']', '').replace(' ', '')
            allowed_ids = [int(i) for i in clean_str.split(',') if i.strip().isdigit()]
        
        if allowed_ids:
            res['countries'] = request.env['res.country'].browse(allowed_ids)
        
        if default_id and not kw.get('country_id'):
            default_country = request.env['res.country'].browse(int(default_id))
            if default_country.exists():
                res['country'] = default_country
                if 'checkout' in res:
                    res['checkout']['country_id'] = default_country.id
            
        return res

#==================================================================================================

    # 1. Make Email Optional by removing it from the mandatory list
    def _get_mandatory_fields(self, country_id=None):
        res = super()._get_mandatory_fields(country_id=country_id)
        if 'email' in res:
            res.remove('email')
        return res

    # 2. Handle the page load and form submission
    @http.route(['/shop/address'], type='http', auth="public", methods=['GET', 'POST'], website=True, sitemap=False)
    def address(self, **kw):
        allowed_ids_str = request.env['ir.config_parameter'].sudo().get_param('website.allowed_country_ids_str', '')
        
        # Validation on submission
        if request.httprequest.method == 'POST' and allowed_ids_str and kw.get('country_id'):
            clean_str = allowed_ids_str.replace('[', '').replace(']', '').replace(' ', '')
            allowed_ids = [int(i) for i in clean_str.split(',') if i.strip().isdigit()]
            
            try:
                submitted_id = int(kw['country_id'])
                if submitted_id not in allowed_ids:
                    return request.redirect('/shop/address?error=Invalid+Country')
            except ValueError:
                pass
                
        response = super().address(**kw)
        
        # Force City/State to be completely blank on NEW address loads
        if hasattr(response, 'qcontext') and 'checkout' in response.qcontext:
            checkout = response.qcontext['checkout']
            
            # ONLY modify values if checkout is a Dictionary (New Address)
            if isinstance(checkout, dict):
                if not checkout.get('state_id'):
                    checkout['state_id'] = ''
                    
                if not checkout.get('city_id'):
                    checkout['city_id'] = ''
                    
                if not checkout.get('city'):
                    checkout['city'] = ''
                    
        return response

    # 3. Intercept the Javascript AJAX request for states
    @http.route(['/shop/country_infos/<model("res.country"):country>'], type='json', auth="public", methods=['POST'], website=True)
    def country_infos(self, country, mode, **kw):
        res = super().country_infos(country, mode, **kw)
        
        # When JS asks for the states of Egypt, inject a fake empty state at index 0.
        if 'states' in res and isinstance(res['states'], list):
            res['states'].insert(0, ('', 'State / Province...', ''))
            
        return res

    # 4. Form Validation: Validate Egypt Phone Number Formats
    def checkout_form_validate(self, mode, all_form_values, data):
        error, error_message = super().checkout_form_validate(mode, all_form_values, data)
        
        # Extract submitted values
        phone = (data.get('phone') or '').strip()
        country_id = data.get('country_id')
        
        if country_id:
            try:
                country = request.env['res.country'].browse(int(country_id))
                if country.code == 'EG':
                    if not phone:
                        error['phone'] = 'error'
                        error_message.append("Phone number is required.")
                    elif not phone.isdigit():
                        error['phone'] = 'error'
                        error_message.append("Phone number must contain only digits (no letters or symbols).")
                    elif len(phone) != 11:
                        error['phone'] = 'error'
                        error_message.append("Egyptian phone numbers must be exactly 11 digits.")
                    elif not phone.startswith('01'):
                        error['phone'] = 'error'
                        error_message.append("Egyptian phone numbers must start with '01'.")
            except Exception:
                pass
                
        return error, error_message

    # 5. NEW: Real-time AJAX Pre-Confirmation Payment Proof Upload
    @http.route(['/shop/payment/upload_proof_ajax'], type='json', auth="public", methods=['POST'], website=True)
    def upload_proof_ajax(self, file_name, file_content, **kwargs):
        order = request.website.sale_get_order()
        if not order:
            return {'success': False, 'message': 'No active order found.'}
        
        try:
            # Clean up the base64 URL data stream prefix if present
            if ',' in file_content:
                file_content = file_content.split(',')[1]
            
            # Create the document attachment directly tied to the active draft quotation
            attachment = request.env['ir.attachment'].sudo().create({
                'name': file_name,
                'type': 'binary',
                'datas': file_content,
                'res_model': 'sale.order',
                'res_id': order.id,
            })
            
            # Post notice to chatter logs
            order.message_post(
                body=f"📸 <b>Pre-Confirmation Payment Proof Uploaded via Checkout:</b> {file_name}",
                attachment_ids=[attachment.id]
            )
            
            # Update order internal remarks to ensure immediate visibility
            order.write({
                'note': (order.note or '') + f"\n[Pre-Payment Proof Attached: {file_name}]"
            })
            
            return {'success': True, 'message': 'File uploaded successfully!'}
        except Exception as e:
            return {'success': False, 'message': str(e)}
        

    @http.route(['/shop/cart/add_sample'], type='json', auth="public", website=True)
    def add_sample_to_cart(self, product_id, **kw):
        order = request.website.sale_get_order(force_create=True)
        
        # 1. Foolproof lookup: Try finding as a product.product (variant) first
        fabric = request.env['product.product'].sudo().browse(int(product_id))
        
        # If it doesn't exist as a variant, check if it's a product.template ID
        if not fabric.exists():
            template = request.env['product.template'].sudo().browse(int(product_id))
            if template.exists():
                # Grab its first available variant
                fabric = template.product_variant_id

        if not fabric.exists():
            return {'error': 'Product not found.'}

        if not fabric.allow_sample or fabric.qty_available <= 0:
            return {'error': 'Sample not available for this item.'}

        sample_product = fabric.sample_product_id or request.env['product.product'].sudo().search([('default_code', '=', 'FABRIC-SWATCH')], limit=1)

        if not sample_product:
            return {'error': 'Sample master product not configured.'}

        # 2. Use display_name to capture the full variant details (color, size, etc.)
        line_description = f"{fabric.display_name}"

        # 3. Check for existing swatch line for THIS specific variant
        existing_line = order.order_line.filtered(
            lambda l: l.is_fabric_swatch and l.product_id.id == sample_product.id and l.name == line_description
        )[:1]

        if existing_line:
            existing_line.sudo().write({'product_uom_qty': existing_line.product_uom_qty + 1})
        else:
            # 4. Create the line with correct pricing, name, and flag
            request.env['sale.order.line'].sudo().create({
                'order_id': order.id,
                'product_id': sample_product.id,
                'name': line_description,
                'product_uom_qty': 1,
                'price_unit': fabric.sample_price,
                'is_fabric_swatch': True,  
            })

        return {'success': True, 'cart_quantity': order.cart_quantity}


    def _prepare_product_values(self, product, category, search, **kwargs):
        #Sanitize incoming 'attrib' query parameters to prevent IndexError when v[1] is accessed
        try:
            attrib_list = request.httprequest.args.getlist('attrib')
            # Keep only properly formatted 'attrib' params containing 'attribute_id-value_id'
            valid_attribs = [v for v in attrib_list if v and len(v.split('-')) == 2]

            if len(valid_attribs) != len(attrib_list):
                args = request.httprequest.args.to_dict(flat=False)
                args['attrib'] = valid_attribs
                request.httprequest.args = ImmutableMultiDict(args)
        except Exception:
            pass

        values = super()._prepare_product_values(product, category, search, **kwargs)

        # Pre-select clicked virtual card variant (?v=<variant_id>) and pass active show_separately_on_ecom values
        if 'product' in values:
            tmpl = values['product']
            separate_lines = tmpl.attribute_line_ids.filtered(
                lambda l: getattr(l, 'show_separately_on_ecom', False)
            )

            selected_variant = request.env['product.product']
            raw_v = request.httprequest.args.get('v') or kwargs.get('v')
            if raw_v and str(raw_v).isdigit():
                variant = request.env['product.product'].sudo().browse(int(raw_v))
                if (
                    variant.exists()
                    and variant.product_tmpl_id.id == tmpl.id
                    and not getattr(variant, 'website_hidden', False)
                ):
                    selected_variant = variant

            ctx_updates = {}
            if selected_variant:
                ctx_updates['preselect_variant_id'] = selected_variant.id

            if separate_lines:
                if selected_variant:
                    separate_ptavs = selected_variant.product_template_attribute_value_ids.filtered(
                        lambda ptav: ptav.attribute_line_id.id in separate_lines.ids
                    )
                else:
                    first_combo = tmpl._get_first_possible_combination()
                    separate_ptavs = (
                        first_combo.filtered(
                            lambda ptav: ptav.attribute_line_id.id in separate_lines.ids
                        )
                        if first_combo
                        else request.env['product.template.attribute.value']
                    )

                if separate_ptavs:
                    ctx_updates['separate_ecom_ptav_ids'] = separate_ptavs.ids

            if ctx_updates:
                values['product'] = tmpl.with_context(**ctx_updates)

        return values

#======================================================================================================

    def _sanitize_attrib_params(self):
        #Safely strip out malformed 'attrib' parameters that cause IndexError in Odoo shop.
        try:
            query_string = request.httprequest.query_string.decode('utf-8')
            if 'attrib=' in query_string:
                attrib_list = request.httprequest.args.getlist('attrib')
                valid_attribs = []
                for val in attrib_list:
                    parts = val.split('-')
                    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                        valid_attribs.append(val)
                
                if len(valid_attribs) != len(attrib_list):
                    args = request.httprequest.args.to_dict(flat=False)
                    if valid_attribs:
                        args['attrib'] = valid_attribs
                    else:
                        args.pop('attrib', None)
                    request.httprequest.args = ImmutableMultiDict(args)
        except Exception:
            pass
    

    @route()
    def shop(self, page=0, category=None, search='', ppg=False, **post):
        self._sanitize_attrib_params()

        # 1. Always pass page=1 to super() so Odoo's template-level pagination never empties `products` on virtual-card pages 2, 3, ...
        res = super().shop(page=1, category=category, search=search, ppg=ppg, **post)

        if hasattr(res, 'qcontext') and 'search_product' in res.qcontext:
            original_products = res.qcontext['search_product']
            pricelist = res.qcontext.get('pricelist')

            # 2. Expand matching templates into virtual cards
            expanded_products = []
            for tmpl in original_products:
                try:
                    if hasattr(tmpl, 'get_ecom_virtual_cards'):
                        cards = tmpl.get_ecom_virtual_cards()
                        if cards:
                            expanded_products.extend(cards)
                    else:
                        expanded_products.append(tmpl)
                except Exception:
                    expanded_products.append(tmpl)

            # 3. Determine precise category pager URL (checking both argument and qcontext)
            pager_url = "/shop"
            active_category = category if (category and len(category) > 0) else res.qcontext.get('category')

            if active_category:
                try:
                    cat_slug = request.env['ir.http'].slug(active_category)
                    pager_url = f"/shop/category/{cat_slug}"
                except Exception:
                    cat_id = active_category.id if hasattr(active_category, 'id') else active_category
                    if cat_id:
                        pager_url = f"/shop/category/{cat_id}"

            # 4. Paginate BEFORE computing prices so we only compute for cards on the current page
            ppg = res.qcontext.get('ppg', 20)
            ppr = res.qcontext.get('ppr', 4)
            page = max(int(page or 1), 1)

            total_count = len(expanded_products)

            url_args = post.copy()
            for key, val in request.httprequest.args.items():
                if key not in url_args:
                    url_args[key] = val

            pager = request.website.pager(url=pager_url, total=total_count, page=page, step=ppg, scope=7, url_args=url_args)
            res.qcontext['pager'] = pager

            start = pager['offset']
            end = start + ppg
            page_products = expanded_products[start:end]

            # 5. Compute prices ONLY ONCE per unique template on the current page (avoids 20x-60x redundant _get_combination_info calls)
            products_prices = {}
            page_template_ids = []
            for prod in page_products:
                tmpl_rec = prod.template if getattr(prod, '_is_virtual', False) else prod
                t_id = tmpl_rec.id
                if t_id not in products_prices:
                    page_template_ids.append(t_id)
                    ecom_price = getattr(tmpl_rec, 'ecommerce_price', 0.0) or getattr(tmpl_rec, 'list_price', 0.0)
                    ecom_disc = getattr(tmpl_rec, 'ecommerce_discount', 0.0) or 0.0
                    price_reduce = ecom_price * (1.0 - (ecom_disc / 100.0)) if ecom_disc > 0 else ecom_price
                    products_prices[t_id] = {
                        'price_reduce': price_reduce,
                        'price_unit': ecom_price,
                        'list_price': ecom_price,
                    }

            res.qcontext['products_prices'] = products_prices

            def robust_get_prices(product):
                p_id = getattr(product, 'id', product)
                if hasattr(p_id, 'id'):
                    p_id = p_id.id
                return products_prices.get(p_id, {
                    'price_reduce': getattr(product, 'ecommerce_price', getattr(product, 'list_price', 0.0)),
                    'price_unit': getattr(product, 'ecommerce_price', getattr(product, 'list_price', 0.0)),
                    'list_price': getattr(product, 'ecommerce_price', getattr(product, 'list_price', 0.0)),
                })

            res.qcontext['get_product_prices'] = robust_get_prices
            res.qcontext['products'] = request.env['product.template'].browse(page_template_ids)
            res.qcontext['search_product'] = page_products
            res.qcontext['bins'] = TableCompute().process(page_products, len(page_products), ppr)
            res.qcontext['bins_count'] = total_count
            res.qcontext['search_count'] = total_count

        return res

    


class RandomCarouselController(http.Controller):

    @http.route('/ecom_enhance/random_carousel_data', type='http', auth='public', website=True, csrf=False)
    def get_random_carousel_data(self, limit=10, category_id=None, tag_id=None, **kwargs):
        #HTTP endpoint returning dynamic random cards filtered by category or tag.
        ProductTemplate = request.env['product.template'].sudo()
        
        cat_id = int(category_id) if category_id and str(category_id) not in ['None', ''] else None
        t_id = int(tag_id) if tag_id and str(tag_id) not in ['None', ''] else None
        
        cards = ProductTemplate.get_random_virtual_carousel_items(
            limit=int(limit), category_id=cat_id, tag_id=t_id
        )
        
        formatted_cards = []
        for card in cards:
            currency = card.get('currency')
            formatted_cards.append({
                'url': card.get('url', '#'),
                'name': card.get('name', ''),
                'image_url': card.get('image_url', ''),
                'price': card.get('price', 0.0),
                'list_price': card.get('list_price', 0.0),
                'has_discount': card.get('has_discount', False),
                'currency_symbol': currency.symbol if currency else 'LE',
                'currency_position': currency.position if currency else 'after',
            })
            
        return request.make_json_response(formatted_cards)


"""
    @route()
        def shop(self, page=0, category=None, search='', ppg=False, **post):
            self._sanitize_attrib_params()
    
            res = super().shop(page=page, category=category, search=search, ppg=ppg, **post)
            
            if hasattr(res, 'qcontext') and 'search_product' in res.qcontext:
                original_products = res.qcontext['search_product']
                expanded_products = []
                
                for tmpl in original_products:
                    if hasattr(tmpl, 'get_ecom_virtual_cards'):
                        virtual_cards = tmpl.get_ecom_virtual_cards()
                        expanded_products.extend(virtual_cards)
                    else:
                        expanded_products.append(tmpl)
                        
                res.qcontext['search_product'] = expanded_products
                
                ppg = res.qcontext.get('ppg', 20)
                ppr = res.qcontext.get('ppr', 4)
                # Pass len(expanded_products) as the limit so TableCompute doesn't truncate our virtual cards
                res.qcontext['bins'] = TableCompute().process(expanded_products, len(expanded_products), ppr)
                res.qcontext['bins_count'] = len(expanded_products)
    
                pricelist = res.qcontext.get('pricelist')
                
                if original_products and hasattr(original_products, '_get_sales_prices'):
                    safe_prices_dict = original_products.sudo()._get_sales_prices(pricelist)
                else:
                    safe_prices_dict = {}
                    
                def robust_get_prices(product):
                    target = getattr(product, 'template', product)
                    if hasattr(target, '_name') and target._name == 'product.product':
                        target = target.product_tmpl_id
                    return safe_prices_dict.get(target.id, {})
    
                res.qcontext['get_product_prices'] = robust_get_prices
    
            return res

"""