from odoo import models, fields

class AccountInvoiceReport(models.Model):
    _inherit = 'account.invoice.report'

    # --- Field Definitions ---
    standard_price = fields.Float(
        string="Cost", 
        group_operator="avg", 
        readonly=True
    )
    last_purchase_price = fields.Float(
        string="Last Purchase Price", 
        group_operator="avg", 
        readonly=True
    )
    profitability = fields.Float(
        string="Profit (%)", 
        group_operator="avg", 
        readonly=True
    )
    product_unit_price = fields.Float(
        string="List Price", 
        group_operator="avg", 
        readonly=True
    )
    employee_id = fields.Many2one(
        'hr.employee', 
        string='Employee', 
        readonly=True
    )
    parent_categ_id = fields.Many2one(
        'product.category', 
        string='Parent Category', 
        readonly=True
    )
    no_commission = fields.Boolean(
        string="No Commission", 
        readonly=True
    )
    product_tmpl_id = fields.Many2one(
        'product.template', 
        string='Product Template', 
        readonly=True
    )
    
    # Renamed to avoid PostgreSQL column ambiguity
    custom_payment_state = fields.Selection([
        ('not_paid', 'Not Paid'),
        ('in_payment', 'In Payment'),
        ('paid', 'Paid'),
        ('partial', 'Partially Paid'),
        ('reversed', 'Reversed')
    ], string='Payment Status', readonly=True)

    # --- SQL Construction ---

    def _select(self):
        res = super()._select()
        
        # Cost from ir_property (standard_price)
        res += ", COALESCE(prop_cost.value_float, 0.0) AS standard_price"
        
        # Last Purchase Price from the product template
        res += ", template.last_purchase_price AS last_purchase_price"
        
        # Profitability Calculation based on Last Purchase Price
        res += """
            , CASE 
                WHEN line.quantity > 0 AND line.price_subtotal > 0
                THEN (
                    ((line.price_subtotal / line.quantity) - (COALESCE(template.last_purchase_price, 0.0) * COALESCE(product.qf_value, 1.0))) 
                    / NULLIF(line.price_subtotal / line.quantity, 0)
                ) * 100.0 
                ELSE 0.0 
              END AS profitability
        """
        
        # Additional Mapping
        res += ", template.list_price AS product_unit_price"
        res += ", move.employee_id AS employee_id"
        res += ", template_category.parent_id AS parent_categ_id"
        res += ", line.no_commission AS no_commission"
        res += ", template.id AS product_tmpl_id"
        
        # Direct table reference to avoid query ambiguity
        res += ", move.payment_state AS custom_payment_state" 
        
        return res

    def _from(self):
        res = super()._from()
        
        if 'LEFT JOIN ir_property prop_cost' not in res:
            res += """
                LEFT JOIN ir_property prop_cost ON (
                    prop_cost.name = 'standard_price' AND 
                    prop_cost.res_id = 'product.product,' || product.id AND 
                    (prop_cost.company_id = move.company_id OR prop_cost.company_id IS NULL)
                )
            """
        
        if 'LEFT JOIN product_category template_category' not in res:
            res += " LEFT JOIN product_category template_category ON template_category.id = template.categ_id"
            
        return res

    def _group_by(self):
        res = super()._group_by()
        
        res += ", prop_cost.value_float"
        res += ", template.last_purchase_price"
        res += ", product.qf_value"
        res += ", template.list_price"
        res += ", move.employee_id"
        res += ", template_category.parent_id"
        res += ", line.no_commission"
        res += ", template.id"
        
        # Added matching table reference here too
        res += ", move.payment_state" 
        
        return res