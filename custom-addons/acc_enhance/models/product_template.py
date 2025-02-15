from odoo import models, fields, api

class ProductTemplate(models.Model):
    _inherit = "product.template"

    price_before_discount = fields.Float(string="Price Before Discount", store=True)
    product_discount = fields.Float(string="Discount (%)", default=0.0)

    @api.onchange('list_price')
    def _onchange_list_price_set_price_before_discount(self):
        """Set price_before_discount when list_price is changed."""
        for template in self:
            if not template.price_before_discount:
                template.price_before_discount = template.list_price  # Store original price
            if template.price_before_discount:
                discount_percentage = ((template.price_before_discount - template.list_price) / template.price_before_discount) * 100
                template.product_discount = max(discount_percentage, 0.0)

    @api.onchange('product_discount', 'price_before_discount')
    def _onchange_discount_apply(self):
        """Adjust list_price based on discount percentage."""
        for template in self:
            if template.price_before_discount:
                discount_amount = (template.price_before_discount * template.product_discount) / 100
                template.list_price = template.price_before_discount - discount_amount
            else:
                template.list_price = template.price_before_discount

    @api.onchange('list_price')
    def _onchange_list_price_recalculate_discount(self):
        """Recalculate discount percentage if list_price changes manually."""
        for template in self:
            if template.price_before_discount and template.list_price:
                discount_percentage = ((template.price_before_discount - template.list_price) / template.price_before_discount) * 100
                template.product_discount = max(discount_percentage, 0.0)
