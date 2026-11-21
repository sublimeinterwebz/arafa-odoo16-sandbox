from odoo import models, fields, api
from datetime import timedelta, time
import datetime
from odoo.tools.float_utils import float_round

class ProductTemplate(models.Model):
    _inherit = "product.template"

    detailed_type = fields.Selection(
        default='product'
    )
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

    last_purchase_price = fields.Monetary(
        string="Last Purchase Price", 
        currency_field='currency_id', 
        help="Last net price from a posted vendor bill."
    )

    hide_lots_serials = fields.Boolean(
        string="Hide Lots/Serial Numbers",
        compute="_compute_hide_lots_serials",
        store=False
    )

    @api.depends()
    def _compute_hide_product_cost(self):
        for move in self:
            move.hide_product_cost = self.env.user.has_group("acc_enhance.group_product_cost")

    @api.depends()
    def _compute_hide_lots_serials(self):
        hide = self.env.user.has_group("acc_enhance.group_hide_lots_serials")
        for template in self:
            template.hide_lots_serials = hide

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


    def write(self, vals):
        # 1. Standard save
        result = super(ProductTemplate, self).write(vals)

        for record in self:
            # Bypass logic if name isn't set to avoid errors
            en_name = record.with_context(lang='en_US').sudo().name or ""
            ar_name = record.with_context(lang='ar_001').sudo().name or ""

            # Scenario A: English is a copy -> Mirror the Arabic name
            if '(copy)' in en_name.lower() or '(نسخة)' in en_name:
                if ar_name and '(copy)' not in ar_name.lower() and '(نسخة)' not in ar_name:
                    # Overwrite English base with the clean Arabic name
                    record.with_context(lang='en_US').sudo().write({'name': ar_name})

            # Scenario B: Arabic is a copy -> Mirror the English name
            elif '(copy)' in ar_name.lower() or '(نسخة)' in ar_name:
                if en_name and '(copy)' not in en_name.lower() and '(نسخة)' not in en_name:
                    # Overwrite Arabic translation with the clean English name
                    record.with_context(lang='ar_001').sudo().write({'name': en_name})
                    
        return result
                
    def _compute_sales_count(self):
        if not self.user_has_groups('sales_team.group_sale_salesman'):
            for template in self:
                template.sales_count = 0.0
            return True

        # Fallback date check (last 365 days)
        date_from = fields.Datetime.to_string(fields.datetime.combine(
            fields.datetime.now() - timedelta(days=365), time.min
        ))

        for template in self:
            if not template.id:
                template.sales_count = 0.0
                continue

            # 1. Gather all variant IDs for this template (including archived ones)
            variant_ids = template.with_context(active_test=False).product_variant_ids.ids
            
            if not variant_ids:
                template.sales_count = 0.0
                continue

            # 2. Execute SQL query calculating net quantity across all variants
            query = """
                SELECT SUM(CASE WHEN am.move_type = 'out_refund' THEN -aml.quantity ELSE aml.quantity END) as net_qty
                FROM account_move_line aml
                JOIN account_move am ON aml.move_id = am.id
                WHERE aml.product_id IN %s
                  AND am.state = 'posted'
                  AND am.date >= %s
                  AND am.move_type IN ('out_invoice', 'out_refund')
            """
            
            self.env.cr.execute(query, (tuple(variant_ids), date_from))
            result = self.env.cr.fetchone()
            
            # Fetch total net quantity (default to 0.0 if query returns None)
            net_qty = result[0] if result and result[0] is not None else 0.0
            
            # 3. Apply product unit of measure rounding
            template.sales_count = float_round(net_qty, precision_rounding=template.uom_id.rounding)