from odoo import models, fields

class AccountInvoiceReport(models.Model):
    _inherit = 'account.invoice.report'

    product_unit_price = fields.Float(
        string="Standard Unit Price",
        group_operator="avg",
        readonly=True,
    )

    def _select(self):
        # Add product.unit_price (the alias for product_product) as product_unit_price
        res = super()._select()
        res += ", product.unit_price AS product_unit_price"
        return res

    def _group_by(self):
        # Group by the same expression
        res = super()._group_by()
        res += ", product.unit_price"
        return res
