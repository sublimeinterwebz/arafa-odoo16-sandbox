from odoo import models, fields, api, _

class ProductProduct(models.Model):
    _inherit = "product.product"

    price_after_discount = fields.Float(
        string="Discounted Price",
        compute='_compute_discounted_price',
        store=True,
        readonly=True  # Allows updates on variants if needed
    )

    last_purchase_price = fields.Monetary(
        string="Last Purchase Price",
        compute='_compute_last_purchase_price',
        inverse='_set_last_purchase_price',
        search='_search_last_purchase_price',
        currency_field='currency_id',
    )

    @api.depends('product_tmpl_id.last_purchase_price')
    def _compute_last_purchase_price(self):
        for product in self:
            product.last_purchase_price = product.product_tmpl_id.last_purchase_price

    def _set_last_purchase_price(self):
        for product in self:
            product.product_tmpl_id.last_purchase_price = product.last_purchase_price

    def _search_last_purchase_price(self, operator, value):
        return [('product_tmpl_id.last_purchase_price', operator, value)]
    
    product_discount = fields.Float(
        string="Discount (%)",
        related="product_tmpl_id.product_discount",
        store=True,
        readonly=False
    )

    unit_price_bd = fields.Float(string='Unit Price', compute ='_compute_unit_price_bdis', store=True)
    
    unit_price = fields.Float(string='Net Unit Price', compute ='_compute_unit_price', store=True)

    hide_product_cost = fields.Boolean(
        string="Lock cost and purchase",
        compute="_compute_hide_product_cost",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_hide_product_cost(self):
        for move in self:
            move.hide_product_cost = self.env.user.has_group("acc_enhance.group_product_cost")

    @api.depends('qf_value', 'lst_price', 'product_discount')
    def _compute_unit_price(self):        
        for product in self:
            product.unit_price = product.qf_value * product.lst_price * (1-(product.product_discount/100)) 

    @api.depends('qf_value', 'lst_price')
    def _compute_unit_price_bdis(self):        
        for product in self:
            product.unit_price_bd = product.qf_value * product.lst_price 

    @api.depends('lst_price', 'product_discount')
    def _compute_discounted_price(self):        
        for product in self:
            product.price_after_discount = product.lst_price * (1-(product.product_discount/100)) 
                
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


    # We create a new field that is stored in the database
    full_product_name = fields.Char(
        string="Full Product Name", 
        compute="_compute_full_product_name", 
        store=True
    )

    @api.depends(
        'name', 
        'default_code', 
        'product_template_attribute_value_ids', 
        'product_template_attribute_value_ids.name',
        'product_template_attribute_value_ids.product_attribute_value_id.name'
    )
    def _compute_full_product_name(self):
        for product in self:
            # 1. Get the variant string (e.g., "Creamer")
            variant = product.product_template_attribute_value_ids._get_combination_name()
            
            # 2. Basic format: Name (Variant)
            name = variant and "%s (%s)" % (product.name, variant) or product.name
            
            # 3. Optional: Add the Internal Reference [CODE] if you want it exactly like the UI
            if product.default_code:
                name = "[%s] %s" % (product.default_code, name)
            
            product.full_product_name = name
