import re
import base64
from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale

class WebsiteSaleCustom(WebsiteSale):

    def _get_product_variant_id(self, product_template, product_id, combination, **kwargs):
        """ Fallback if a hidden variant ID is forced in the request parameters """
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
            # If it is an Odoo record (Edit Address), we bypass this to preserve existing data and prevent crashes
            if isinstance(checkout, dict):
                if not checkout.get('state_id'):
                    checkout['state_id'] = ''
                    
                if not checkout.get('city_id'):
                    checkout['city_id'] = ''
                    
                if not checkout.get('city'):
                    checkout['city'] = ''
                    
        return response

    # 3. NEW: Intercept the Javascript AJAX request for states
    @http.route(['/shop/country_infos/<model("res.country"):country>'], type='json', auth="public", methods=['POST'], website=True)
    def country_infos(self, country, mode, **kw):
        res = super().country_infos(country, mode, **kw)
        
        # When JS asks for the states of Egypt, inject a fake empty state at index 0.
        # This stops the browser from defaulting to Alexandria.
        if 'states' in res and isinstance(res['states'], list):
            res['states'].insert(0, ('', 'State / Province...', ''))
            
        return res

    # 4. Make Email Optional by removing it from the mandatory list
    def _get_mandatory_fields(self, country_id=None):
        res = super(WebsiteSale, self)._get_mandatory_fields(country_id=country_id)
        if 'email' in res:
            res.remove('email')
        return res
    
    # 4. Form Validation: Validate Egypt Phone Number Formats
    def checkout_form_validate(self, mode, all_form_values, data):
        # FIX: Changed to modern super() to prevent AttributeError
        error, error_message = super().checkout_form_validate(mode, all_form_values, data)
        
        # Extract submitted values
        phone = (data.get('phone') or '').strip()
        country_id = data.get('country_id')
        
        if country_id:
            try:
                # Browse country database safely to check its ISO Code
                country = request.env['res.country'].browse(int(country_id))
                
                # Check if selected country is Egypt (Code: EG)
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
        )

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
    