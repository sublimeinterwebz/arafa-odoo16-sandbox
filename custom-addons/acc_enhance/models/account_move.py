from odoo import models, fields, api, _
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError
import json
from odoo.tools.misc import formatLang
from odoo.tools.float_utils import float_round


class AccountMove(models.Model):
    _inherit = 'account.move'

    invoice_date = fields.Date(default=fields.Date.today)

    grouped_line_ids = fields.One2many(
        'purchase.order.line.grouped',
        'move_id',
        string='Grouped Lines',
        readonly=False
    )

    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('review', 'Pricing Review'),  
            ('posted', 'Posted'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        default='draft',
    )

    hide_post_button = fields.Boolean(compute='_compute_hide_post_button', store=True)

    discount_total = fields.Monetary(string='Discount', compute='_compute_discount_total', store=True)

    amount_before_discount = fields.Monetary(string='Amount Untaxed', compute='_compute_amount_before_discount', store=True)

    custom_line_ids = fields.One2many(
        'account.move.line',      # same related model
        'move_id',                # same foreign key
        string='Pricing Lines',
        copy=False,
        readonly=True,
        domain=[('display_type', 'in', ('product', 'line_section', 'line_note'))],
        states={'draft': [('readonly', False)]},
    )

    credit_note_count = fields.Integer(
        string='Credit Notes',
        compute='_compute_credit_note_count',
        store=False,
    )

#    employee_id = fields.Many2one(
#        'hr.employee',
#        string='Employee',
#        help='Select the employee associated with this invoice.',
#        required=True,
#    )

    def action_view_credit_notes(self):
        self.ensure_one()
        credit_notes = self.env['account.move'].search([
            ('move_type', '=', 'out_refund'),
            ('invoice_origin', '=', self.name),
        ])
        action = self.env.ref('account.action_move_out_refund_type').read()[0]
        if len(credit_notes) == 1:
            action.update({
                'res_id': credit_notes.id,
                'view_mode': 'form',
                'views': [(False, 'form')],
                'target': 'current',
            })
        else:
            action.update({
                'domain': [('id', 'in', credit_notes.ids)],
                'view_mode': 'tree,form',
            })
        return action
    
    @api.depends('invoice_line_ids.price_unit', 'invoice_line_ids.discount', 'invoice_line_ids.tq')
    def _compute_discount_total(self):
        for move in self:
            discount = 0.0
            for line in move.invoice_line_ids:
                original_amount = line.price_unit * line.tq
                # Discount percentage (e.g. 10 for 10%)
                discount += original_amount * (line.discount / 100.0)
            move.discount_total = discount

    @api.depends('invoice_line_ids.price_unit', 'invoice_line_ids.tq')
    def _compute_amount_before_discount(self):
        for move in self:
            total = 0.0
            for line in move.invoice_line_ids:
                # Calculate original line amount (without discount)
                total += line.price_unit * line.tq
            move.amount_before_discount = total


    @api.depends('selling_mode', 'state')
    def _compute_hide_post_button(self):
        for record in self:
            if record.selling_mode == 'wholesale':
                record.hide_post_button = True
            elif record.selling_mode == 'retail' and record.state == 'posted':
                record.hide_post_button = True
            else:
                record.hide_post_button = False

            
    def action_group_lines(self):
        """Groups invoice lines by product template for the current account move."""
        for move in self:
            # Use a dictionary to group by product_template_id
            grouped_data = {}
            for line in move.invoice_line_ids:
                product_template_id = line.product_id.product_tmpl_id.id
                product_id = line.product_id.id
                if product_id not in grouped_data:
                    grouped_data[product_id] = {
                        'total_quantity': 0.0,
                        'total_price': 0.0,
                        'count': 0.0,
                        'product_discount': 0.0,
                    }
                grouped_data[product_id]['total_quantity'] += line.tq  # Assuming `tq` exists
                grouped_data[product_id]['count'] += line.quantity
                grouped_data[product_id]['total_price'] += line.price_unit * line.tq
                grouped_data[product_id]['product_discount'] += line.discount * line.tq

            # Find existing grouped lines
            existing_lines = {line.product_id.id: line for line in move.grouped_line_ids}

            for product_id, data in grouped_data.items():
                if product_id in existing_lines:
                    # Update existing record
                    existing_lines[product_id].write({
                        'bprice': data['total_price'] / data['total_quantity'] if data['total_quantity'] else 0.0,
                        'product_discount': data['product_discount'] / data['total_quantity'] if data['total_quantity'] else 0.0,
                        'total_quantity': data['total_quantity'],
                    })
                else:
                    # Create new record if not found
                    self.env['purchase.order.line.grouped'].create({
                        'move_id': move.id,
                        'product_template_id': product_template_id,
                        'product_id': product_id,
                        'bprice': data['total_price'] / data['total_quantity'] if data['total_quantity'] else 0.0,
                        'product_discount': data['product_discount'] / data['total_quantity'] if data['total_quantity'] else 0.0,
                        'total_quantity': data['total_quantity'],
                    })

            # Delete records that are no longer needed
            to_delete = set(existing_lines.keys()) - set(grouped_data.keys())
            move.grouped_line_ids.filtered(lambda l: l.product_id.id in to_delete).unlink()

    @api.model
    def create(self, vals):
        move = super(AccountMove, self).create(vals)
        # Run action_group_lines() only for customer invoices and credit notes in draft state
        if move.state == 'draft' and move.move_type in ['out_invoice', 'out_refund']:
            move.action_group_lines()
        return move

    def write(self, vals):
        result = super(AccountMove, self).write(vals)
        # Iterate over the recordset, so that if some moves are customer invoices/credit notes in draft state, run the method.
        for move in self:
            if move.state == 'draft' and move.move_type in ['out_invoice', 'out_refund']:
                move.action_group_lines()
        return result


    def action_set_to_review(self):
        for record in self:
            # Update the 'review' field to True and set the 'state' to 'review'
            record.write({
                'state': 'review',
            })
    
    def action_set_to_unreview(self):
        for record in self:
            record.write({
                'state': 'draft',
            })

    def action_post_2(self):
        # First, check available quantities for all moves
        self._check_available_quantities()

        moves_with_payments = self.filtered('payment_id')
        other_moves = self - moves_with_payments
        
        # Post moves with payments
        if moves_with_payments:
            moves_with_payments.payment_id.action_post()
        
        # Post other moves
        if other_moves:
            other_moves._post(soft=False)
        
        # Call the update_acc_move_lines method
        self.update_acc_move_lines()
        
        return False
    
    def update_acc_move_lines(self):
        """Update the price_unit of related account.move.line records for each grouped line only if the invoice is draft."""
        for invoice in self:
            # Check if the invoice is in draft state
        #    if invoice.state != 'draft':
        #        raise UserError("You can only update lines for draft invoices.")

            for grouped_line in invoice.grouped_line_ids:
                product_id = grouped_line.product_id.id if grouped_line.product_id else False
                
                if not product_id:
                    raise UserError(f"Product Template is missing for grouped line ID {grouped_line.id}.")

                # Search for related account.move.line records instead of purchase.order.line
                related_lines = self.env['account.move.line'].search([
                    ('move_id', '=', invoice.id),
                    ('product_id', '=', product_id),
                ])

                if not related_lines:
                    raise UserError(f"No lines found for product template {grouped_line.product_template_id.name}.")

                for line in related_lines:
                    line.price_unit = grouped_line.bprice
                    line.discount = grouped_line.product_discount

    def button_draft_and_update(self):  
        """  
        Runs button_draft() and then calls update_acc_move_lines()  
        """  
        # Call the original button_draft method  
        self.button_draft() 

        # Check if the move_type is 'out_invoice' (Customer Invoice)
        if self.move_type == 'out_invoice':
            self.update_acc_move_lines_price()

    def update_acc_move_lines_price(self):
        """
        Updates price_unit and discount in account.move.line 
        based on lst_price and product_discount from product.product.
        """
        for move in self:
            for line in move.invoice_line_ids:
                if line.product_id:
                    # Fetch lst_price and product_discount from product.product
                    new_price_unit = line.product_id.lst_price
                    new_discount = line.product_id.product_discount

                    # Update the move line with new values
                    line.write({
                        'price_unit': new_price_unit,
                        'discount': new_discount
                    })

    def action_return_or_credit_note(self):
        self.ensure_one()
        delivery = self.env['stock.picking'].search([
            ('origin', '=', self.name),
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', '=', 'done')
        ], limit=1)

        if delivery:
            return {
                'name': 'Return Picking',
                'type': 'ir.actions.act_window',
                'res_model': 'stock.return.picking',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'active_id': delivery.id,
                    'active_ids': [delivery.id],
                    'active_model': 'stock.picking',
                    'return_from_credit_note': True,
                    'source_invoice_id': self.id,              # ← pass original invoice
                },
            }
        else:
            return {
                'name': 'Reverse Invoice',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move.reversal',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_move_ids': [self.id],
                    'active_model': 'account.move',
                    'active_ids': [self.id],
                },
            }

    @api.depends('name')
    def _compute_credit_note_count(self):
        for move in self:
            if move.move_type != 'out_invoice' or not move.name:
                move.credit_note_count = 0
                continue

            # Count credit notes where invoice_origin matches this invoice's name
            count = self.env['account.move'].search_count([
                ('move_type', '=', 'out_refund'),
                ('invoice_origin', '=', move.name),
                ('state', '!=', 'cancel')
            ])
            move.credit_note_count = count

    def _check_available_quantities(self):
        for move in self:
            if move.move_type != 'out_invoice':
                continue

            if not move.invoice_origin or move.invoice_origin == '0':
                continue

            source_location = move.picking_type_id.default_location_src_id
            if not source_location:
                raise UserError(_("No source location is defined for this operation."))

            seen_lines = {}
            for line in move.invoice_line_ids:
                product = line.product_id
                if not product or product.detailed_type != 'product':
                    continue

                lot = None
                if product.tracking != 'none' and line.barcode_lookup:
                    lot = self.env['stock.lot'].search([
                        ('name', '=', line.barcode_lookup),
                        ('product_id', '=', product.id)
                    ], limit=1)

                key = (product.id, lot.id if lot else None)

                if key in seen_lines:
                    seen_lines[key] += line.quantity
                else:
                    seen_lines[key] = line.quantity

                uom_rounding = product.uom_id.rounding

                if product.tracking != 'none' and lot:
                    quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                        product, location_id=source_location, lot_id=lot
                    )
                else:
                    quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                        product, location_id=source_location
                    )

                quantity_on_hand = float_round(quantity_on_hand, precision_rounding=uom_rounding)

                if seen_lines[key] > quantity_on_hand:
                    lot_msg = f" (Lot/Serial: {lot.name})" if lot else ""
                    warehouse = move.picking_type_id.warehouse_id
                    raise UserError(_(
                        f"Not enough stock for product {product.display_name}{lot_msg}.\n"
                        f"Warehouse: {warehouse.display_name if warehouse else 'N/A'}\n"
                        f"Location: {source_location.display_name}\n"
                        f"Available: {quantity_on_hand:.2f}, Requested: {seen_lines[key]:.2f}"
                    ))

    def action_post_3(self):
        self._check_available_quantities()
        return super().action_post()
    
#####################################################################################################################    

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
