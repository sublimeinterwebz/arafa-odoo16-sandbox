from odoo import models, fields, api, _
from datetime import timedelta, time
import datetime
from odoo.tools.float_utils import float_round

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

    last_invoiced = fields.Date(string="Last Sold", store=True)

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

    hide_lots_serials = fields.Boolean(
        string="Hide Lots/Serial Numbers",
        compute="_compute_hide_lots_serials",
        store=False
    )

    @api.depends()
    def _compute_hide_product_cost(self):
        for move in self:
            move.hide_product_cost = self.env.user.has_group("acc_enhance.group_product_cost")

    @api.depends()
    def _compute_hide_lots_serials(self):
        hide = self.env.user.has_group("acc_enhance.group_hide_lots_serials")
        for product in self:
            product.hide_lots_serials = hide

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


    full_product_name = fields.Char(
        string="Full Product Name",
        compute="_compute_full_product_name",
        search="_search_full_product_name",
        store=False,
    )

    @api.depends(
        'name',
        'default_code',
        'product_template_attribute_value_ids',
        'product_template_attribute_value_ids.name',
        'product_template_attribute_value_ids.product_attribute_value_id.name',
    )
    @api.depends_context('lang')
    def _compute_full_product_name(self):
        for product in self:
            # 1. Get the variant string (e.g., "Creamer")
            variant = product.product_template_attribute_value_ids._get_combination_name()

            # 2. Basic format: Name (Variant)
            base_name = product.name or ""
            name = variant and "%s (%s)" % (base_name, variant) or base_name

            # 3. Optional: Add the Internal Reference [CODE] if you want it exactly like the UI
            if product.default_code:
                name = "[%s] %s" % (product.default_code, name)

            product.full_product_name = name

    def _search_full_product_name(self, operator, value):
        lang = self.env.lang or 'en_US'
        if not value and operator in ('ilike', 'like', '=ilike', '=like'):
            return [(1, '=', 1)]
        if not value and operator in ('not ilike', 'not like'):
            return [(0, '=', 1)]

        sql_operators = {
            'ilike': 'ILIKE',
            'not ilike': 'NOT ILIKE',
            'like': 'LIKE',
            'not like': 'NOT LIKE',
            '=ilike': 'ILIKE',
            '=like': 'LIKE',
            '=': '=',
            '!=': '!=',
            'in': 'IN',
            'not in': 'NOT IN',
        }
        sql_op = sql_operators.get(operator)
        if not sql_op:
            return [('name', operator, value)]

        if operator in ('ilike', 'not ilike', 'like', 'not like'):
            param_val = '%%%s%%' % value
        elif operator in ('in', 'not in'):
            if not value:
                return [(0, '=', 1)] if operator == 'in' else [(1, '=', 1)]
            param_val = tuple(value)
        elif value is False:
            param_val = ''
        else:
            param_val = value

        query = f"""
            SELECT sub.id
            FROM (
                SELECT
                    pp.id,
                    CONCAT(
                        CASE WHEN pp.default_code IS NOT NULL AND pp.default_code != ''
                             THEN CONCAT('[', pp.default_code, '] ')
                             ELSE ''
                        END,
                        COALESCE(pt.name->>%(lang)s, pt.name->>'en_US', ''),
                        CASE WHEN COUNT(pav.id) > 0
                             THEN CONCAT(
                                 ' (',
                                 STRING_AGG(
                                     COALESCE(pav.name->>%(lang)s, pav.name->>'en_US', ''),
                                     ', ' ORDER BY pa.sequence, ptav.id
                                 ),
                                 ')'
                             )
                             ELSE ''
                        END
                    ) AS full_name
                FROM product_product pp
                JOIN product_template pt ON pt.id = pp.product_tmpl_id
                LEFT JOIN product_variant_combination pvc ON pvc.product_product_id = pp.id
                LEFT JOIN product_template_attribute_value ptav ON ptav.id = pvc.product_template_attribute_value_id
                LEFT JOIN product_attribute_value pav ON pav.id = ptav.product_attribute_value_id
                LEFT JOIN product_attribute pa ON pa.id = ptav.attribute_id
                GROUP BY pp.id, pt.id
            ) sub
            WHERE sub.full_name {sql_op} %(val)s
        """
        self.env.cr.execute(query, {'lang': lang, 'val': param_val})
        product_ids = [row[0] for row in self.env.cr.fetchall()]
        return [('id', 'in', product_ids)]

    def _compute_sales_count(self):
        if not self.user_has_groups('sales_team.group_sale_salesman'):
            for product in self:
                product.sales_count = 0.0
            return True

        # Fallback date check (last 365 days)
        date_from = fields.Datetime.to_string(fields.datetime.combine(
            fields.datetime.now() - timedelta(days=365), time.min
        ))

        # Filter out records that don't have an ID yet (newly opened forms)
        valid_ids = [p_id for p_id in self.ids if p_id]
        if not valid_ids:
            for product in self:
                product.sales_count = 0.0
            return True

        # execute direct raw SQL for accurate, fast arithmetic
        query = """
            SELECT aml.product_id,
                   SUM(CASE WHEN am.move_type = 'out_refund' THEN -aml.quantity ELSE aml.quantity END) as net_qty
            FROM account_move_line aml
            JOIN account_move am ON aml.move_id = am.id
            WHERE aml.product_id IN %s
              AND am.state = 'posted'
              AND am.date >= %s
              AND am.move_type IN ('out_invoice', 'out_refund')
            GROUP BY aml.product_id
        """
        
        self.env.cr.execute(query, (tuple(valid_ids), date_from))
        query_results = {row[0]: row[1] for row in self.env.cr.fetchall()}

        # Map results back to the records
        for product in self:
            if not product.id:
                product.sales_count = 0.0
                continue
            
            # Fetch quantities calculated by SQL (default to 0.0 if no moves found)
            net_qty = query_results.get(product.id, 0.0)
            
            # Apply product unit of measure rounding
            product.sales_count = float_round(net_qty, precision_rounding=product.uom_id.rounding)

    @api.depends('stock_valuation_layer_ids')
    @api.depends_context('to_date', 'company')
    def _compute_value_svl(self):
        # 1. Execute the base calculation logic first
        super(ProductProduct, self)._compute_value_svl()
        
        # 2. Adjust total_value using the custom TQ field
        # We loop through self to ensure all records (including 'remaining') are handled safely
        for product in self:
            if product.quantity_svl:
                product.total_value = product.avg_cost * product.tq
            else:
                product.total_value = 0.0