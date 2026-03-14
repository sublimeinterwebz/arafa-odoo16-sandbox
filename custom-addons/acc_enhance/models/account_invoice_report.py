from odoo import models, fields

class AccountInvoiceReport(models.Model):
    _inherit = 'account.invoice.report'

    product_unit_price = fields.Float(
        string="Standard Unit Price",
        group_operator="avg",
        readonly=True,
    )

    employee_id = fields.Many2one('hr.employee', string='Employee', readonly=True)

    parent_categ_id = fields.Many2one('product.category', string='Parent Category', readonly=True)

    def _select(self):
        res = super()._select()
        res += ", product.unit_price AS product_unit_price"
        res += ", move.employee_id AS employee_id"
        # product_category is typically aliased as 'template' (the template.categ_id) 
        # but the actual category table is often joined to get the parent_id.
        # We use the 'template' reference already available in the base query.
        res += ", template.categ_id AS parent_categ_id" 
        return res

    def _group_by(self):
        res = super()._group_by()
        res += ", product.unit_price"
        res += ", move.employee_id"
        res += ", template.categ_id"
        return res