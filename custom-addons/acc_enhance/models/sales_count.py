from odoo import fields, models, api
from odoo.tools import float_round
from datetime import datetime, timedelta

class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _compute_sales_count(self):
        r = {}
        self.sales_count = 0

        # Ensure only users with the appropriate group can see this information
        #if not self.user_has_groups('sales_team.group_sale_salesman'):
        #    return r

        # Define the time range for the past 365 days
        date_from = datetime.now() - timedelta(days=365)

        # Define the domain for invoice lines including credit notes
        domain = [
            ('move_id.state', '=', 'posted'),  # Only posted invoices/credit notes
            ('move_id.move_type', 'in', ['out_invoice', 'out_refund']),  # Customer invoices and credit notes
            ('product_id', 'in', self.ids),  # Filter by product(s)
            ('move_id.invoice_date', '>=', fields.Datetime.to_string(date_from)),  # Invoices from the last 365 days
        ]

        # Group by product_id and sum the quantity
        group_data = self.env['account.move.line'].read_group(
            domain, ['product_id', 'quantity'], ['product_id']
        )

        # Map results to the products
        for group in group_data:
            r[group['product_id'][0]] = group['quantity']

        # Assign the computed sales count to each product
        for product in self:
            product.sales_count = float_round(r.get(product.id, 0), precision_rounding=product.uom_id.rounding)

        return r
