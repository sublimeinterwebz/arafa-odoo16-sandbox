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