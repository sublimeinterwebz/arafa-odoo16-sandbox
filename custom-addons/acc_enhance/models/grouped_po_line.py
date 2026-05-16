from odoo import api, _, models, fields, exceptions
from odoo.exceptions import UserError
from odoo.tools import float_round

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

    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product Variant',
        required=True,
        store=True,
        readonly=True
    )
    
    bprice = fields.Float(string='Purchase Price', required=True, readonly=True)

    bprice_mirror = fields.Float(string='New Price', readonly=False, default=False)
    
    total_quantity = fields.Float(string='Total Quantity', readonly=True)

    count = fields.Float(string='Count', readonly=True)
    
    sale_price = fields.Float(string='Selling Price', related='product_template_id.price_after_discount', readonly=True)
    
    product_discount = fields.Float(string='Discount', readonly=True)

    product_discount_mirror = fields.Float(string='New Discount', readonly=False,default=False)

    profit_percentage = fields.Char(
        string="Profit %", 
        compute='_compute_profit_percentage', 
        store=False, 
        readonly=True
    )

    @api.onchange('bprice_mirror')
    def _onchange_bprice_mirror(self):
        """
        When the user modifies the price, automatically pull the existing 
        discount into the mirror field if it is currently zero.
        """
        for record in self:
            # Check if the user is actively entering a price and the discount mirror is untouched (0.0)
            if record.bprice_mirror and record.product_discount_mirror == 0.0:
                record.product_discount_mirror = record.product_discount

    @api.depends('bprice', 'sale_price')
    def _compute_profit_percentage(self):
        """Compute the profit percentage and format it as a percentage string."""
        for record in self:
            if record.sale_price:  # Avoid division by zero
                profit = (record.sale_price - record.bprice) / record.sale_price
                record.profit_percentage = f"{profit:.2%}"  # Format as percentage with two decimals
            else:
                record.profit_percentage = "N/A"  # If sale_price is 0 or missing, show 'N/A'
    
    price_subtotal = fields.Float(
        string='Subtotal', 
        compute='_compute_price_subtotal', 
        store=True
    )

    @api.depends('bprice', 'total_quantity', 'product_discount')
    def _compute_price_subtotal(self):
        for line in self:
            # Formula: (Price * Qty) * (1 - Discount/100)
            discount_factor = 1 - (line.product_discount / 100.0)
            line.price_subtotal = (line.bprice * line.total_quantity) * discount_factor

    def delete_related_move_lines(self):
        """Deletes related account.move.line and purchase.order.line.grouped records 
        only if the associated move is in the 'draft' state."""
        for record in self:
            if not record.move_id:
                raise exceptions.UserError("No related account.move found for this record.")

            # Check if the move is in draft state
            if record.move_id.state != 'draft':
                raise exceptions.UserError("You can only delete related records when the invoice is in 'Draft' state. Please set it to draft first.")

            # Find all matching account.move.line records
            move_lines = self.env['account.move.line'].search([
                ('move_id', '=', record.move_id.id),
                ('product_id', '=', record.product_id.id)
            ])

            # Find all related purchase.order.line.grouped records
            grouped_lines = self.env['purchase.order.line.grouped'].search([
                ('move_id', '=', record.move_id.id),
                ('product_id', '=', record.product_id.id)
            ])

            # Unlink the related records
            if move_lines:
                move_lines.unlink()  # Delete account.move.line records
            if grouped_lines:
                grouped_lines.unlink()  # Delete purchase.order.line.grouped records


    @api.onchange('bprice_mirror', 'product_discount_mirror')
    def _onchange_prices_and_validation(self):
        for line in self:
            # 1. RUN AUTO-POPULATION FALLBACKS FIRST
            # If a discount is entered but the price mirror is untouched, copy the current price
            if line.product_discount_mirror and line.bprice_mirror == 0.0:
                line.bprice_mirror = line.bprice

            # 2. GUARD CONDITION
            # If both mirrors are 0.0, the user hasn't interacted with this row yet.
            # We skip validation to prevent false-positive UserErrors on untouched rows.
            if line.bprice_mirror == 0.0 and line.product_discount_mirror == 0.0:
                continue

            # 3. VALIDATION PREREQUISITES
            move = line.move_id
            if not move or not getattr(move, 'increase_price', False):
                continue

            if line.move_type not in ('out_invoice', 'out_refund'):
                continue

            if not line.product_id:
                continue

            # 4. MATH AND VALIDATION
            # Because step 1 ran first, line.bprice_mirror safely holds the fallback price now
            attempted_price = float(line.bprice_mirror or 0.0)
            attempted_discount = float(line.product_discount_mirror or 0.0)
            attempted_effective = attempted_price * (1.0 - (attempted_discount / 100.0))

            # Fetch reference rules
            listprice, listdiscount = line._get_pricelist_reference_price(product=line.product_id)
            reference_effective = listprice * (1.0 - (listdiscount or 0.0) / 100.0)

            # Precision Rounding
            precision = line.env['decimal.precision'].precision_get('Product Price')
            attempted_effective = float_round(attempted_effective, precision_digits=precision)
            reference_effective = float_round(reference_effective, precision_digits=precision)

            # Minimum Price Enforcer
            if attempted_effective < reference_effective:
                prod_name = line.product_id.display_name
                raise UserError(_(
                    "You are not authorized to set a price below the allowed minimum.\n\n"
                    "Product: %s\n"
                    "Minimum allowed effective price: %.2f\n"
                    "Your attempted effective price: %.2f"
                ) % (prod_name, reference_effective, attempted_effective))


    def _get_pricelist_reference_price(self, product=None, qty=None, uom=None, date=None):
        """Compute reference (listprice, listdiscount) for given product/move.
        If product is None, use self.product_id.
        Mirrors the original logic from account.move.line.
        """
        self.ensure_one()
        move = self.move_id
        product = product or self.product_id
        if not product:
            return 0.0, 0.0

        qty = float(qty if qty is not None else (getattr(self, "quantity", 1.0) or 1.0))
        uom = uom or getattr(self, "product_uom", False) or getattr(self, "product_uom_id", False) or False
        date = date or getattr(move, "invoice_date", None) or getattr(move, "date", None)

        # defaults from product
        listprice = product.lst_price or 0.0
        listdiscount = getattr(product, "product_discount", 0.0) or 0.0

        pricelist = getattr(move, "pricelist_id", False)
        if not pricelist:
            return listprice, listdiscount

        price_pl = None
        rule_id = None
        try:
            if hasattr(pricelist, "_compute_price_rule"):
                price_data = pricelist._compute_price_rule(product, qty, uom, date)
                if isinstance(price_data, dict):
                    price_pl, rule_id = price_data.get(product.id, (None, None))
                elif isinstance(price_data, (list, tuple)):
                    price_pl = price_data[0] if len(price_data) > 0 else None
                    rule_id = price_data[1] if len(price_data) > 1 else None
            elif hasattr(pricelist, "_get_product_price"):
                price_pl = pricelist._get_product_price(product, qty, uom=uom, date=date)
                rule_id = None
        except Exception:
            return listprice, listdiscount

        if not rule_id:
            return product.lst_price or 0.0, getattr(product, "product_discount", 0.0) or 0.0

        discount_policy = getattr(pricelist, "discount_policy", "unknown")
        if discount_policy == "with_discount":
            if price_pl is not None:
                listprice = float(price_pl)
            listdiscount = 0.0
        else:
            base_price = float(getattr(product.product_tmpl_id, "list_price", 0.0) or 0.0)
            if price_pl is not None and base_price:
                listdiscount = round((1.0 - (float(price_pl) / base_price)) * 100.0, 2)
                listprice = base_price
            else:
                listdiscount = 0.0
                listprice = base_price

        return float(listprice), float(listdiscount)
    
############################################################################################################################################################

class PurchaseOrderLineGroupedPT(models.Model):
    _name = 'purchase.order.line.grouped.pt'
    _description = 'Grouped Purchase Order Lines PT'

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
    
    bprice = fields.Float(string='Purchase Price', required=True, readonly=True)
    bprice_mirror = fields.Float(string='New Price', readonly=False, default=False)

    total_quantity = fields.Float(string='Total Quantity', readonly=True)
    count = fields.Float(string='Count', readonly=True)
    
    # Corrected relation to use product_template_id
    sale_price = fields.Float(string='Selling Price', related='product_template_id.price_after_discount', readonly=True)
    product_discount = fields.Float(string='Discount', readonly=True)
    product_discount_mirror = fields.Float(string='New Discount', readonly=False,default=False)

    profit_percentage = fields.Char(
        string="Profit %", 
        compute='_compute_profit_percentage', 
        store=False, 
        readonly=True
    )

    @api.onchange('bprice_mirror')
    def _onchange_bprice_mirror(self):
        """
        When the user modifies the price, automatically pull the existing 
        discount into the mirror field if it is currently zero.
        """
        for record in self:
            # Check if the user is actively entering a price and the discount mirror is untouched (0.0)
            if record.bprice_mirror and record.product_discount_mirror == 0.0:
                record.product_discount_mirror = record.product_discount


    @api.depends('bprice', 'sale_price')
    def _compute_profit_percentage(self):
        for record in self:
            if record.sale_price:
                profit = (record.sale_price - record.bprice) / record.sale_price
                record.profit_percentage = f"{profit:.2%}"
            else:
                record.profit_percentage = "N/A"

    price_subtotal = fields.Float(
        string='Subtotal', 
        compute='_compute_price_subtotal', 
        store=True
    )

    @api.depends('bprice', 'total_quantity', 'product_discount')
    def _compute_price_subtotal(self):
        for line in self:
            # Formula: (Price * Qty) * (1 - Discount/100)
            discount_factor = 1 - (line.product_discount / 100.0)
            line.price_subtotal = (line.bprice * line.total_quantity) * discount_factor
    
    def delete_related_move_lines_pt(self):
        for record in self:
            if not record.move_id:
                raise exceptions.UserError("No related account.move found.")

            if record.move_id.state != 'draft':
                raise exceptions.UserError("You can only delete records in 'Draft' state.")

            # FIX: Search move lines where the product's template matches
            move_lines = self.env['account.move.line'].search([
                ('move_id', '=', record.move_id.id),
                ('product_id.product_tmpl_id', '=', record.product_template_id.id)
            ])

            grouped_lines = self.env['purchase.order.line.grouped.pt'].search([
                ('move_id', '=', record.move_id.id),
                ('product_template_id', '=', record.product_template_id.id)
            ])

            if move_lines:
                move_lines.unlink()
            if grouped_lines:
                grouped_lines.unlink()


    @api.onchange('bprice_mirror', 'product_discount_mirror')
    def _onchange_prices_and_validation(self):
        for line in self:
            # 1. RUN AUTO-POPULATION FALLBACKS FIRST
            # If a discount is entered but the price mirror is untouched, copy the current price
            if line.product_discount_mirror and line.bprice_mirror == 0.0:
                line.bprice_mirror = line.bprice

            # 2. GUARD CONDITION
            # If both mirrors are 0.0, the user hasn't interacted with this row yet.
            # We skip validation to prevent false-positive UserErrors on untouched rows.
            if line.bprice_mirror == 0.0 and line.product_discount_mirror == 0.0:
                continue

            # 3. VALIDATION PREREQUISITES
            move = line.move_id
            if not move or not getattr(move, 'increase_price', False):
                continue

            if line.move_type not in ('out_invoice', 'out_refund'):
                continue

            if not line.product_template_id:
                continue

            # 4. MATH AND VALIDATION
            # Because step 1 ran first, line.bprice_mirror safely holds the fallback price now
            attempted_price = float(line.bprice_mirror or 0.0)
            attempted_discount = float(line.product_discount_mirror or 0.0)
            attempted_effective = attempted_price * (1.0 - (attempted_discount / 100.0))

            # Fetch reference rules
            listprice, listdiscount = line._get_pricelist_reference_price(product_tmpl=line.product_template_id)
            reference_effective = listprice * (1.0 - (listdiscount or 0.0) / 100.0)

            # Precision Rounding
            precision = line.env['decimal.precision'].precision_get('Product Price')
            attempted_effective = float_round(attempted_effective, precision_digits=precision)
            reference_effective = float_round(reference_effective, precision_digits=precision)

            # Minimum Price Enforcer
            if attempted_effective < reference_effective:
                prod_name = line.product_template_id.display_name
                raise UserError(_(
                    "You are not authorized to set a price below the allowed minimum.\n\n"
                    "Product: %s\n"
                    "Minimum allowed effective price: %.2f\n"
                    "Your attempted effective price: %.2f"
                ) % (prod_name, reference_effective, attempted_effective))


    def _get_pricelist_reference_price(self, product_tmpl=None, qty=None, uom=None, date=None):
        """Compute reference for Template."""
        self.ensure_one()
        move = self.move_id
        # FIX: Ensure we have a product.product record for the pricelist engine
        template = product_tmpl or self.product_template_id
        if not template:
            return 0.0, 0.0
        
        # Most pricelist logic requires product.product; use the first variant
        product = template.product_variant_id or template.product_variant_ids[:1]

        qty = float(qty if qty is not None else 1.0)
        uom = uom or template.uom_id
        date = date or getattr(move, "invoice_date", None) or getattr(move, "date", None)

        listprice = template.list_price or 0.0
        listdiscount = getattr(template, "product_discount", 0.0) or 0.0

        pricelist = getattr(move, "pricelist_id", False)
        if not pricelist or not product:
            return listprice, listdiscount

        price_pl = None
        rule_id = None
        try:
            # We use the product variant here to ensure pricelist rules (which often target variants) work
            price_data = pricelist._compute_price_rule(product, qty, uom, date)
            if isinstance(price_data, dict):
                price_pl, rule_id = price_data.get(product.id, (None, None))
        except Exception:
            return listprice, listdiscount

        if not rule_id:
            return listprice, listdiscount

        discount_policy = getattr(pricelist, "discount_policy", "unknown")
        if discount_policy == "with_discount":
            if price_pl is not None:
                listprice = float(price_pl)
            listdiscount = 0.0
        else:
            base_price = float(template.list_price or 0.0)
            if price_pl is not None and base_price:
                listdiscount = round((1.0 - (float(price_pl) / base_price)) * 100.0, 2)
                listprice = base_price
            else:
                listdiscount = 0.0
                listprice = base_price

        return float(listprice), float(listdiscount)