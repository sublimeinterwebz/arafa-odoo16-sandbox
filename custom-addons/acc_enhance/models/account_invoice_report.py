from odoo import models, fields

class AccountInvoiceReport(models.Model):
    _inherit = 'account.invoice.report'

    product_unit_price = fields.Float(string="Standard Unit Price", group_operator="avg", readonly=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', readonly=True)
    parent_categ_id = fields.Many2one('product.category', string='Parent Category', readonly=True)
    no_commission = fields.Boolean(string="No Commission", readonly=True)

    def _select(self):
        res = super()._select()
        res += ", product.unit_price AS product_unit_price"
        res += ", move.employee_id AS employee_id"
        res += ", template_category.parent_id AS parent_categ_id"
        # Pulling the boolean from account_move_line (alias 'line')
        res += ", line.no_commission AS no_commission"
        return res

    def _from(self):
        res = super()._from()
        # Join product_category if not already joined to access parent_id
        if 'LEFT JOIN product_category template_category' not in res:
            res += " LEFT JOIN product_category template_category ON template_category.id = template.categ_id"
        return res

    def _group_by(self):
        res = super()._group_by()
        res += ", product.unit_price"
        res += ", move.employee_id"
        res += ", template_category.parent_id"
        res += ", line.no_commission"
        return res