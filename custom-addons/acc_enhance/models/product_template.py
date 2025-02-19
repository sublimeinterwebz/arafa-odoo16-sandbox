from odoo import models, fields, api

class ProductTemplate(models.Model):
    _inherit = "product.template"

    price_after_discount = fields.Float(string="Discounted Price", store=True)
    product_discount = fields.Float(string="Discount (%)", default=0.0)
    disable_att_extra_price = fields.Boolean (string="Disable Generic Extra Price", default=False)

    @api.onchange('product_discount', 'list_price')
    def _onchange_discount_apply(self):
        """Adjust price_after_discount based on discount percentage."""
        for template in self:
            if template.product_discount:
                discount_amount = (template.list_price * template.product_discount) / 100
                template.price_after_discount = template.list_price - discount_amount
            else:
                template.price_after_discount = template.list_price

    @api.onchange('price_after_discount')
    def _onchange_price_after_discount_recalculate_discount(self):
        """Recalculate discount percentage if list_price changes manually."""
        for template in self:
            if template.price_after_discount and template.list_price:
                discount_percentage = ((template.list_price - template.price_after_discount) / template.list_price) * 100
                template.product_discount = max(discount_percentage, 0.0)
