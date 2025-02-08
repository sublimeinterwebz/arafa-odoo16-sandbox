from odoo import api, models

class ProductLabelReport(models.AbstractModel):
    _name = 'stock_enhance.report_productlabel_custom'
    _description = 'Product Label Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        products = self.env['product.template'].browse(set(docids))  # Use `set()` to remove duplicates
        return {
            'docs': products,
        }

class PPLabelReport(models.AbstractModel):
    _name = 'stock_enhance.report_pplabel_custom'
    _description = 'Product Label Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        products = self.env['product.product'].browse(set(docids))  # Fetch `product.product`
        return {
            'docs': products,
          #  'product_tmpl_id': products.mapped('product_tmpl_id'),  # Get related template
        }
