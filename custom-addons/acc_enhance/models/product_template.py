from odoo import models, fields, api

class ProductTemplate(models.Model):
    _inherit = "product.template"

    product_discount = fields.Float(string="Discount (%)", default=0.0)
    disable_att_extra_price = fields.Boolean (string="Disable Attribute Extra Price", default=False)
    price_after_discount = fields.Float(string="Discounted Price", compute="_compute_discounted_price", inverse="_inverse_discounted_price", store=True)
    taxes_id = fields.Many2many(
        'account.tax',
        'product_taxes_rel',
        'prod_id', 'tax_id',
        string='Customer Taxes',
        default=lambda self: self.env['account.tax']
    )
    
    supplier_taxes_id = fields.Many2many(
        'account.tax',
        'product_supplier_taxes_rel',
        'prod_id', 'tax_id',
        string='Vendor Taxes',
        default=lambda self: self.env['account.tax']
    )

    hide_product_cost = fields.Boolean(
        string="Lock cost and purchase",
        compute="_compute_hide_product_cost",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_hide_product_cost(self):
        for move in self:
            move.hide_product_cost = self.env.user.has_group("acc_enhance.group_product_cost")

    @api.depends('list_price', 'product_discount')
    def _compute_discounted_price(self):
        """ Compute the discounted price based on list_price and product_discount """
        for product in self:
            if product.list_price and product.product_discount:
                product.price_after_discount = product.list_price * (1 - product.product_discount / 100)
            else:
                product.price_after_discount = product.list_price  # Default to list_price if no discount

    def _inverse_discounted_price(self):
        """ When price_after_discount is changed manually, update product_discount """
        for product in self:
            if product.list_price:
                product.product_discount = 100 * (1 - product.price_after_discount / product.list_price)
            else:
                product.product_discount = 0  # Avoid division by zero

    def _default_property_account_income_id(self):
        return False

    def _default_property_account_expense_id(self):
        return False

    property_account_income_id = fields.Many2one(
        'account.account',
        company_dependent=True,
        string='Income Account',
        domain=[('deprecated', '=', False)],
        default=_default_property_account_income_id,
        help="Keep this field empty to use the default value from the product category."
    )

    property_account_expense_id = fields.Many2one(
        'account.account',
        company_dependent=True,
        string='Expense Account',
        domain=[('deprecated', '=', False)],
        default=_default_property_account_expense_id,
        help="Keep this field empty to use the default value from the product category."
    )


"""
    @api.onchange('product_discount', 'list_price')
    def _onchange_discount_apply(self):
        #Adjust price_after_discount based on discount percentage.
        for template in self:
            if template.product_discount:
                discount_amount = (template.list_price * template.product_discount) / 100
                template.price_after_discount = template.list_price - discount_amount
            else:
                template.price_after_discount = template.list_price

    @api.onchange('price_after_discount')
    def _onchange_price_after_discount_recalculate_discount(self):
        #Recalculate discount percentage if list_price changes manually.
        for template in self:
            if template.price_after_discount and template.list_price:
                discount_percentage = ((template.list_price - template.price_after_discount) / template.list_price) * 100
                template.product_discount = max(discount_percentage, 0.0)
"""