from odoo import models, fields, api, _

class ProductProduct(models.Model):
    _inherit = "product.product"

    price_after_discount = fields.Float(
        string="Discounted Price",
        related="product_tmpl_id.price_after_discount",
        store=True,
        readonly=False  # Allows updates on variants if needed
    )
    
    product_discount = fields.Float(
        string="Discount (%)",
        related="product_tmpl_id.product_discount",
        store=True,
        readonly=False
    )

    @api.onchange('product_discount', 'list_price')
    def _onchange_discount_apply(self):
        """Adjust price_after_discount based on discount percentage."""
        for template in self:
            if template.product_discount:
                discount_amount = (template.list_price * template.product_discount) / 100
                template.price_after_discount = template.list_price - discount_amount
            else:
                template.price_after_discount = template.list_price

    @api.onchange('price_after_discount')
    def _onchange_price_after_discount_recalculate_discount(self):
        """Recalculate discount percentage if list_price changes manually."""
        for template in self:
            if template.price_after_discount and template.list_price:
                discount_percentage = ((template.list_price - template.price_after_discount) / template.list_price) * 100
                template.product_discount = max(discount_percentage, 0.0)
                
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
