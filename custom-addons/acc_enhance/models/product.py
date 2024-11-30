from odoo import models, fields, api
from datetime import date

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
    last_updated = fields.Date( string='Last Updated', default=lambda self: date.today() )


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
                                'last_updated': date.today()
                            })
                        else:
                            # Create a new supplierinfo record if it doesn't exist
                            self.env['product.supplierinfo'].create({
                                'partner_id': partner.id,
                                'product_tmpl_id': product.product_tmpl_id.id,
                                'price': price_unit,
                                'currency_id': move.currency_id.id,  # Use the bill's currency
                            })

    def action_post(self):
        res = super(AccountMove, self).action_post()
        self.create_or_update_supplierinfo_on_posted_bill()
        return res