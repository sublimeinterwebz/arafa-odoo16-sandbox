# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.tools import float_is_zero

class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _run_fifo_vacuum(self, company=None):
        # 1. Run the standard Odoo logic first to handle all the SVL creation 
        # and negative stock compensation.
        res = super(ProductProduct, self)._run_fifo_vacuum(company=company)

        # 2. Immediately after, re-correct the standard_price (Cost) for AVCO products.
        # This targets the "Loophole" where Odoo set the price to (Value / Factored Qty).
        if company is None:
            company = self.env.company

        for product in self:
            product = product.with_company(company.id)
            
            # Check if it's AVCO and has a quantity
            if product.cost_method == 'average' and not product.currency_id.is_zero(product.value_svl):
                rounding = product.uom_id.rounding
                if not float_is_zero(product.quantity_svl, precision_rounding=rounding):
                    
                    # Apply your specific calculation: Value / (Qty / QF)
                    # We ensure QF is not zero to avoid division errors
                    qf = product.qf_value or 1.0
                    real_unit_qty = product.quantity_svl * qf
                    
                    if not float_is_zero(real_unit_qty, precision_rounding=rounding):
                        new_cost = product.value_svl / real_unit_qty
                        
                        # We write it back using the same context Odoo uses
                        product.sudo().with_context(disable_auto_svl=True).write({
                            'standard_price': new_cost
                        })
        return res
    
    def _run_fifo(self, quantity, company):
        """
        Fix for FIFO:
        Odoo sets standard_price = candidate_unit_cost.
        We need to ensure it is multiplied by QF.
        """
        vals = super(ProductProduct, self)._run_fifo(quantity, company)
        
        # After super(), Odoo may have updated standard_price to the m2 price.
        # We re-adjust it to the Piece price.
        if self.cost_method == 'fifo' and self.qf_value:
            # Get the current (incorrectly set) price and fix it
            new_price = self.standard_price / self.qf_value
            self.sudo().with_company(company.id).with_context(disable_auto_svl=True).standard_price = new_price
            
        return vals