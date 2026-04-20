from odoo import models, fields

class AccountInvoiceReport(models.Model):
    _inherit = 'account.invoice.report'

    # Adding the Cost field
    standard_price = fields.Float(string="Cost", group_operator="avg", readonly=True)
    
    # Final Profitability Field
    profitability = fields.Float(string="Profit (%)", group_operator="avg", readonly=True)
    
    product_unit_price = fields.Float(string="List Price", group_operator="avg", readonly=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', readonly=True)
    parent_categ_id = fields.Many2one('product.category', string='Parent Category', readonly=True)
    no_commission = fields.Boolean(string="No Commission", readonly=True)

    def _select(self):
        res = super()._select()
        # Fetch the cost from the property join
        res += ", COALESCE(prop_cost.value_float, 0.0) AS standard_price"
        
        # We replace 'line.price_average' with '(line.price_subtotal / NULLIF(line.quantity, 0))'
        # This calculates the actual average price per unit sold
        res += """
            , CASE 
                WHEN line.quantity > 0 AND line.price_subtotal > 0
                THEN (
                    ((line.price_subtotal / line.quantity) - (COALESCE(prop_cost.value_float, 0.0) * COALESCE(product.qf_value, 0.0))) 
                    / (line.price_subtotal / line.quantity)
                ) * 100.0 
                ELSE 0.0 
              END AS profitability
        """
        
        res += ", product.unit_price AS product_unit_price"
        res += ", move.employee_id AS employee_id"
        res += ", template_category.parent_id AS parent_categ_id"
        res += ", line.no_commission AS no_commission"
        return res

    def _from(self):
        res = super()._from()
        if 'LEFT JOIN product_category template_category' not in res:
            res += " LEFT JOIN product_category template_category ON template_category.id = template.categ_id"
        
        res += """
            LEFT JOIN ir_property prop_cost ON (
                prop_cost.name = 'standard_price' AND 
                prop_cost.res_id = 'product.product,' || product.id AND 
                (prop_cost.company_id = move.company_id OR prop_cost.company_id IS NULL)
            )
        """
        return res

    def _group_by(self):
        res = super()._group_by()
        res += ", prop_cost.value_float"
        res += ", product.qf_value"
        res += ", line.price_subtotal" # Added instead of price_average
        res += ", line.quantity"       # Added instead of price_average
        res += ", product.unit_price"
        res += ", move.employee_id"
        res += ", template_category.parent_id"
        res += ", line.no_commission"
        return res