from odoo import models, fields, api, _    
from datetime import datetime
from odoo.exceptions import ValidationError


class Ledger_RS(models.Model):
    _inherit = 'account.move.line'
    _order = 'date asc'

    run_sum=fields.Float(string='Balance', compute="_compute_running_sum", store=False)

    run_sum_cash=fields.Float(string='Balance', compute="_compute_running_sum_cash", store=False)
    
    pre_balance = fields.Float(
        string='Initial Balance',
        compute='_compute_pre_balance',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    pre_balance_cash = fields.Float(
        string='Initial Balance',
        compute='_compute_pre_balance_cash',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    initial_balance = fields.Float(
        string='Initial Balance',
        compute='_compute_initial_balance',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    initial_balance_cash = fields.Float(
        string='Initial Balance',
        compute='_compute_initial_balance_cash',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )
    
    product_template_id = fields.Many2one(
        comodel_name='product.template',  
        string='Product ID',
        related='product_id.product_tmpl_id', 
        store=True,
        readonly=True
    )

    price_after_discount = fields.Float(
        string="Discounted Price",
        compute="_compute_price_after_discount",
        store=True
    )

    @api.depends('price_unit', 'discount')
    def _compute_price_after_discount(self):
        for line in self:
            line.price_after_discount = line.price_unit * (1 - (line.discount) / 100)

    discount = fields.Float(
        string='Discount (%)',
        digits=(16, 8),  # 8 decimal places
        default=0.0,
    )

    list_price = fields.Float(
        string="Product List Price",
        related='product_id.lst_price',
        store=True,
        readonly=True
    )

    list_discount = fields.Float(
        string="Product Discount",
        related='product_id.product_tmpl_id.product_discount',
        store=True,
        readonly=True
    )

    list_price_ad = fields.Float(
        string="Net Price",
        related='product_id.price_after_discount',
        store=True,
        readonly=True
    )

    profit_percentage = fields.Char(
        string="Profit %", 
        compute='_compute_profit_percentage', 
        store=False, 
        readonly=True
    )

    @api.depends('list_price_ad', 'price_after_discount')
    def _compute_profit_percentage(self):
        """Compute the profit percentage and format it as a percentage string."""
        for record in self:
            if record.list_price_ad:  # Avoid division by zero
                profit = (record.list_price_ad - record.price_after_discount) / record.list_price_ad
                record.profit_percentage = f"{profit:.2%}"  # Format as percentage with two decimals
            else:
                record.profit_percentage = "N/A"  # If sale_price is 0 or missing, show 'N/A'
    

    @api.onchange('product_id')
    def _onchange_product_id_set_price_before_discount(self):
        """Set the original price before discount when selecting a product."""
        for line in self:
            if line.move_id.move_type in ['out_invoice', 'out_refund'] and line.product_id:
                line.price_after_discount = line.product_id.price_after_discount  # Use the product's sale price
                line.discount = line.product_id.product_discount

    @api.depends('date', 'balance', 'partner_id')
    def _compute_pre_balance(self):
        for record in self:
            # Get start_date from context or use today's date
            start_date = self.env.context.get('start_date')
            if not start_date:
                start_date = fields.Date.today()
            if isinstance(start_date, str):
                try:
                    start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
                except ValueError:
                    start_date = fields.Date.today()  # fallback

            domain = [
                ('date', '<', start_date),
                ('partner_id', '=', record.partner_id.id),
                ('parent_state', '=', 'posted'),
                ('account_id.account_type', '=', 'liability_payable'),
            ]

            domainb = [
                ('date', '<', start_date),
                ('partner_id', '=', record.partner_id.id),
                ('parent_state', '=', 'posted'),
                ('account_id.account_type', '=', 'asset_receivable'),
            ]

            lines = self.env['account.move.line'].search(domain)
            pre_balance1 = sum(lines.mapped('debit')) - sum(lines.mapped('credit'))

            linesb = self.env['account.move.line'].search(domainb)
            pre_balance2 = sum(linesb.mapped('debit')) - sum(linesb.mapped('credit'))

            record.pre_balance = pre_balance1 + pre_balance2
    
    @api.depends('date', 'balance', 'account_id')
    def _compute_pre_balance_cash(self):
        for record in self:
            # Get start_date from context or use today's date
            start_date = self.env.context.get('start_date')

            domain = [
                ('date', '<', start_date),
                ('account_id', '=', record.account_id.id),
                ('parent_state', '=', 'posted'),
            ]

            lines = self.env['account.move.line'].search(domain)
            record.pre_balance_cash = sum(lines.mapped('balance')) 


    @api.depends('balance')
    def _compute_running_sum(self):
        running_total = 0
        for record in self:
            running_total += record.balance
            record.run_sum = running_total + record.pre_balance
    
    @api.depends('balance')
    def _compute_running_sum_cash(self):
        running_total = 0
        for record in self:
            running_total += record.balance
            record.run_sum_cash = running_total + record.pre_balance_cash

    @api.depends('balance','run_sum')
    def _compute_initial_balance(self):
        for record in self:
            initial_running_total = record.run_sum - record.balance
            record.initial_balance = initial_running_total


    @api.depends('balance','run_sum_cash')
    def _compute_initial_balance_cash(self):
        for record in self:
            initial_running_total = record.run_sum_cash - record.balance
            record.initial_balance_cash = initial_running_total

    
    @api.constrains('product_id', 'barcode_lookup', 'move_id')
    def _check_barcode_for_tracked_products(self):
        for line in self:
            move = line.move_id
            product = line.product_id

            # Check if move is a customer invoice and has no invoice_origin
            if move.move_type == 'out_invoice' and not move.invoice_origin:
                if product and product.tracking != 'none':
                    if not line.barcode_lookup:
                        raise ValidationError(
                            f"You must enter a barcode for the tracked product '{product.display_name}' in pre-delivery customer invoices."
                        )

    @api.onchange('product_id', 'barcode_lookup')
    def _onchange_check_barcode_for_tracked_products(self):
        if not self.move_id or not self.product_id:
            return

        move = self.move_id
        product = self.product_id

        if move.move_type == 'out_invoice' and not move.invoice_origin:
            if product.tracking != 'none' and not self.barcode_lookup:
                return {
                    'warning': {
                        'title': "Missing Barcode",
                        'message': f"You must enter a barcode for the tracked product '{product.display_name}' in pre-delivery customer invoices.",
                        'type': 'notification',
                    }
                }
            
    @api.onchange('product_id', 'quantity', 'move_id.pricelist_id')
    def _onchange_product_or_pricelist(self):
        """Apply pricelist rule when product or quantity changes,
        or when pricelist changes at the invoice level."""
        for line in self:
            move = line.move_id
            if move.move_type not in ('out_invoice', 'out_refund'):  # Only for customer invoices/credit notes
                continue
            if not line.product_id or not move.pricelist_id:
                continue

            price = move.pricelist_id.get_product_price(
                line.product_id,
                line.quantity or 1.0,
                move.partner_id
            )
            line.price_unit = price