from odoo import models, fields, api, _, exceptions
from datetime import date
from collections import defaultdict
import logging
from odoo.exceptions import UserError


_logger = logging.getLogger(__name__)

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    supplier_price = fields.Float(string="Supplier Price", compute='_compute_supplier_price', store=True)
    @api.depends('product_id', 'move_id.partner_id')
    def _compute_supplier_price(self):
        for line in self:
            if line.product_id:
                # Search for supplierinfo that matches the product and partner
                supplierinfo = self.env['product.supplierinfo'].search([
                    ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                    ('partner_id', '=', line.move_id.partner_id.id)
                ], limit=1)
                
                if supplierinfo:
                    # If a matching record is found, use its price
                    line.supplier_price = supplierinfo.price
                else:
                    # If no matching record, find the lowest price for the product
                    supplierinfos = self.env['product.supplierinfo'].search([
                        ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id)
                    ])
                    if supplierinfos:
                        line.supplier_price = min(supplierinfos.mapped('price'))
                    else:
                        # Final fallback: use the standard_price from the product
                        line.supplier_price = line.product_id.standard_price
            else:
                # Default to 0.0 if no product is set
                line.supplier_price = 0.0
  
    @api.depends('product_id', 'product_uom_id')
    def _compute_price_unit(self):
        for line in self:
            if not line.product_id or line.display_type in ('line_section', 'line_note'):
                continue
            if line.move_id.is_sale_document(include_receipts=True):
                document_type = 'sale'
            elif line.move_id.is_purchase_document(include_receipts=True):
                document_type = 'purchase'
            else:
                document_type = 'other'
            line.price_unit = line.product_id._get_tax_included_unit_price(
                line.move_id.company_id,
                line.move_id.currency_id,
                line.move_id.date,
                document_type,
                fiscal_position=line.move_id.fiscal_position_id,
                product_uom=line.product_uom_id,
                partner_id=line.move_id.partner_id  # Pass the partner_id here
            )

class ProductSupplierInfo(models.Model):
    _inherit = 'product.supplierinfo'
    last_updated = fields.Date( string='Last Updated', readonly=False )


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def create_or_update_supplierinfo_on_posted_bill(self):
        for move in self:
            if move.move_type == 'in_invoice' and move.state == 'posted':
                for line in move.invoice_line_ids:
                    product = line.product_id
                    partner = move.partner_id
                    price_unit = line.price_unit

                    if product and partner:
                        # Check if a supplierinfo record already exists for this product and supplier
                        existing_supplierinfo = self.env['product.supplierinfo'].search([
                            ('product_tmpl_id', '=', product.product_tmpl_id.id),
                            ('partner_id', '=', partner.id),  # Ensure 'partner.id' is an integer
                        ], limit=1)

                        if existing_supplierinfo:
                            # Update the price if the record exists
                            existing_supplierinfo.write({
                                'price': price_unit,
                                'last_updated': move.invoice_date
                            })
                        else:
                            # Create a new supplierinfo record if it doesn't exist
                            self.env['product.supplierinfo'].create({
                                'partner_id': partner.id,
                                'product_tmpl_id': product.product_tmpl_id.id,
                                'price': price_unit,
                                'last_updated': move.invoice_date,
                                'currency_id': move.currency_id.id,  # Use the bill's currency
                                
                            })

    def action_post(self):
        res = super(AccountMove, self).action_post()
        self.create_or_update_supplierinfo_on_posted_bill()
        return res



class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    #sale_price = fields.Float(string='Selling Price', related='product_id.list_price', readonly=True)
    #product_name = fields.Char(string='Product Name', related='product_id.name', store=True, readonly=True)
    product_template_id = fields.Many2one(
        comodel_name='product.template',  
        string='Product ID',
        related='product_id.product_tmpl_id', 
        store=True,
        readonly=True
    )


    
