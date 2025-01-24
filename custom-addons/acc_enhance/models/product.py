from odoo import models, fields, api, _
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

class ProductProduct(models.Model):
    _inherit = "product.product"
    def _get_tax_included_unit_price(self, company, currency, document_date, document_type,
                                 is_refund_document=False, product_uom=None, product_currency=None,
                                 product_price_unit=None, product_taxes=None, fiscal_position=None,
                                 partner_id=None):
        # Helper to get the price unit from different models.
        #    This is needed to compute the same unit price in different models (sale order, account move, etc.) with same parameters.
        #
        product = self

        assert document_type

        if product_uom is None:
            product_uom = product.uom_id
        if not product_currency:
            if document_type == 'sale':
                product_currency = product.currency_id
            elif document_type == 'purchase':
                product_currency = company.currency_id
        if product_price_unit is None:
            if document_type == 'sale':
                product_price_unit = product.with_company(company).lst_price
            elif document_type == 'purchase': 
                account_move = self.env['account.move'].new({'partner_id': partner_id})
                account_move_line = self.env['account.move.line'].new({
                    'product_id': product.id,
                    'move_id': account_move.id,
                })
                account_move_line._compute_supplier_price()
                product_price_unit = account_move_line.supplier_price
            else:
                return 0.0
        if product_taxes is None:
            if document_type == 'sale':
                product_taxes = product.taxes_id.filtered(lambda x: x.company_id == company)
            elif document_type == 'purchase':
                product_taxes = product.supplier_taxes_id.filtered(lambda x: x.company_id == company)
        # Apply unit of measure.
        if product_uom and product.uom_id != product_uom:
            product_price_unit = product.uom_id._compute_price(product_price_unit, product_uom)

        # Apply fiscal position.
        if product_taxes and fiscal_position:
            product_price_unit = self._get_tax_included_unit_price_from_price(
                product_price_unit,
                currency,
                product_taxes,
                fiscal_position=fiscal_position,
                is_refund_document=is_refund_document,
            )

        # Apply currency rate.
        if currency != product_currency:
           
            product_price_unit = product_currency._convert(product_price_unit, currency, company, document_date, round=False)
        return product_price_unit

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

class PurchaseOrderLineGrouped(models.Model):
    _name = 'purchase.order.line.grouped'
    _description = 'Grouped Purchase Order Lines'

    purchase_order_id = fields.Many2one('purchase.order', string='Purchase Order', ondelete='cascade')
    
    move_id = fields.Many2one('account.move', string='Account Move', ondelete='cascade')

    move_type = fields.Selection(
        related='move_id.move_type',
        store=False, 
        string="Move Type",
    )

    product_template_id = fields.Many2one(
        comodel_name='product.template',
        string='Product Template',
        required=True,
        store=True,
        readonly=True
    )
    
    bprice = fields.Float(string='Purchase Price', required=True, readonly=False)
    
    total_quantity = fields.Float(string='Total Quantity', readonly=True)
    
    sale_price = fields.Float(string='Selling Price', related='product_template_id.list_price', readonly=True)
    
    profit_percentage = fields.Char(
        string="Profit %", 
        compute='_compute_profit_percentage', 
        store=False, 
        readonly=True
    )

    @api.depends('bprice', 'sale_price')
    def _compute_profit_percentage(self):
        """Compute the profit percentage and format it as a percentage string."""
        for record in self:
            if record.sale_price:  # Avoid division by zero
                profit = (record.sale_price - record.bprice) / record.sale_price
                record.profit_percentage = f"{profit:.2%}"  # Format as percentage with two decimals
            else:
                record.profit_percentage = "N/A"  # If sale_price is 0 or missing, show 'N/A'
    
class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    grouped_line_ids = fields.One2many(
        'purchase.order.line.grouped',
        'purchase_order_id',
        string='Grouped Lines',
        readonly=False
    )
    state = fields.Selection([
        ('draft', 'RFQ'),
        ('sent', 'RFQ Sent'),
        ('review', 'Pricing Review'),  
        ('to approve', 'To Approve'),
        ('purchase', 'Purchase Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled')
    ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)

    total_value = fields.Float(
        string="Untaxed Total",
        compute="_compute_total_value",
        store=False,
    )

    @api.depends('grouped_line_ids.bprice', 'grouped_line_ids.total_quantity')
    def _compute_total_value(self):
        for order in self:
            order.total_value = sum(line.bprice * line.total_quantity for line in order.grouped_line_ids)


    def action_group_lines(self):
        """Groups purchase order lines by product template for the current purchase order."""
        for order in self:
            # Clear existing grouped lines for the current order
            order.grouped_line_ids.unlink()

            # Use a dictionary to group by product_template_id
            grouped_data = {}
            for line in order.order_line:
                product_template_id = line.product_id.product_tmpl_id.id
                if product_template_id not in grouped_data:
                    grouped_data[product_template_id] = {
                        'total_quantity': 0.0,
                        'total_price': 0.0,
                    }
                grouped_data[product_template_id]['total_quantity'] += line.tq
                grouped_data[product_template_id]['total_price'] += line.price_unit * line.tq

            # Create grouped lines for the current order
            for product_template_id, data in grouped_data.items():
                self.env['purchase.order.line.grouped'].create({
                    'purchase_order_id': order.id,
                    'product_template_id': product_template_id,
                    'bprice': data['total_price'] / data['total_quantity'] if data['total_quantity'] else 0.0,
                    'total_quantity': data['total_quantity'],
                })
                
    @api.model
    def create(self, vals):
        # Create the purchase order record
        order = super(PurchaseOrder, self).create(vals)
        
        # Call the method to group lines only if the state is 'draft'
        if order.state == 'draft':
            order.action_group_lines()
        
        return order

    def write(self, vals):
        # Call the original write method
        result = super(PurchaseOrder, self).write(vals)

        # Check if the state is 'draft' either in vals or current state
        if ('state' in vals and vals['state'] == 'draft') or (self.state == 'draft'):
            self.action_group_lines()

        return result


    def update_purchase_order_lines(self):
        """Update the price_unit of related purchase.order.line records for each grouped line."""
        for po in self:
            for grouped_line in po.grouped_line_ids:
                product_template_id = grouped_line.product_template_id.id if grouped_line.product_template_id else False
                
                if not product_template_id:
                    raise UserError(f"Product Template is missing for grouped line ID {grouped_line.id}.")

                related_lines = self.env['purchase.order.line'].search([
                    ('order_id', '=', po.id),
                    ('product_template_id', '=', product_template_id),
                ])

                if not related_lines:
                    raise UserError(f"No lines found for product template {grouped_line.product_template_id.name}.")

                for line in related_lines:
                    line.price_unit = grouped_line.bprice
    
    
                
    def button_confirm(self):
        for order in self:
            # Check if the order state is 'draft', 'sent', or 'review'
            if order.state not in ['draft', 'sent', 'review']:
                continue
            
            # Validate analytic distribution for order lines
            order.order_line._validate_analytic_distribution()
            
            # Update purchase order lines
            order.update_purchase_order_lines()  # Call the new method here
            
            # Add supplier to the product
            order._add_supplier_to_product()
            
            # Deal with double validation process
            if order._approval_allowed():
                order.button_approve()
            else:
                order.write({'state': 'to approve'})
            
            # Subscribe the partner to the message
            if order.partner_id not in order.message_partner_ids:
                order.message_subscribe([order.partner_id.id])
        
        return True

    
    def action_set_to_review(self):
        for record in self:
            # Update the 'review' field to True and set the 'state' to 'review'
            record.write({
                'state': 'review',
            })

