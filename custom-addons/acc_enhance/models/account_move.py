from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError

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

    @api.depends('selling_mode')
    def _compute_hide_post_button(self):
        for record in self:
            record.hide_post_button = record.selling_mode == 'wholesale'
            
    def action_group_lines(self):
        """Groups invoice lines by product template for the current account move."""
        for move in self:
            # Clear existing grouped lines for the current move
            move.grouped_line_ids.unlink()

            # Use a dictionary to group by product_template_id
            grouped_data = {}
            for line in move.invoice_line_ids:
                product_template_id = line.product_id.product_tmpl_id.id
                if product_template_id not in grouped_data:
                    grouped_data[product_template_id] = {
                        'total_quantity': 0.0,
                        'total_price': 0.0,
                    }
                grouped_data[product_template_id]['total_quantity'] += line.tq  # Assuming `tq` exists
                grouped_data[product_template_id]['total_price'] += line.price_unit * line.tq

            # Create grouped lines for the current move
            for product_template_id, data in grouped_data.items():
                self.env['purchase.order.line.grouped'].create({
                    'move_id': move.id,
                    'product_template_id': product_template_id,
                    'bprice': data['total_price'] / data['total_quantity'] if data['total_quantity'] else 0.0,
                    'total_quantity': data['total_quantity'],
                })

    @api.model
    def create(self, vals):
        # Create the account move record
        move = super(AccountMove, self).create(vals)

        # Call the method to group lines only if the state is 'draft'
        if move.state == 'draft':
            move.action_group_lines()

        return move

    def write(self, vals):
        # Call the original write method
        result = super(AccountMove, self).write(vals)

        # Check if the state is 'draft' either in vals or current state
        if ('state' in vals and vals['state'] == 'draft') or (self.state == 'draft'):
            self.action_group_lines()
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
                product_template_id = grouped_line.product_template_id.id if grouped_line.product_template_id else False
                
                if not product_template_id:
                    raise UserError(f"Product Template is missing for grouped line ID {grouped_line.id}.")

                # Search for related account.move.line records instead of purchase.order.line
                related_lines = self.env['account.move.line'].search([
                    ('move_id', '=', invoice.id),
                    ('product_template_id', '=', product_template_id),
                ])

                if not related_lines:
                    raise UserError(f"No lines found for product template {grouped_line.product_template_id.name}.")

                for line in related_lines:
                    line.price_unit = grouped_line.bprice

    
class Ledger_RS(models.Model):
    _inherit = 'account.move.line'
    _order = 'date asc'

    run_sum=fields.Float(string='Balance', compute="_compute_running_sum", store=False)
    
    pre_balance = fields.Float(
        string='Initial Balance',
        compute='_compute_pre_balance',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    initial_balance = fields.Float(
        string='Initial Balance',
        compute='_compute_initial_balance',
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

#    count_records_before_start_date = fields.Integer(
#        string='Count of Records',
#        compute='_compute_count_records_before_start_date',
#        store=False,
#        help="Count of records with dates smaller than the start_date in the context."
#    )

#    @api.depends('date', 'partner_id')
#    def _compute_count_records_before_start_date(self):
#        for record in self:
            # Retrieve start_date from context or use a default
#            start_date = self.env.context.get('start_date')  # Use a default if not in context

            # Ensure start_date is a date object
#            if isinstance(start_date, str):
#                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()

            # Define the domain
#            domain = [
#                ('date', '<', start_date),
#                ('partner_id', '=', record.partner_id.id),
#                ('parent_state', '=', 'posted'),
#                ('amount_residual', '!=', 0),  # Ensure the move is posted
#                ('account_id.reconcile', '=', True),         # Ensure the line is reconciled
#            ]

            # Count records matching the domain
#            record.count_records_before_start_date = self.env['account.move.line'].search_count(domain)

    @api.depends('date', 'balance', 'partner_id')
    def _compute_pre_balance(self):
        for record in self:
            # Retrieve start_date from context or calculate default
            start_date = self.env.context.get('start_date')

            # Ensure start_date is a date object
            if isinstance(start_date, str):
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()

            # Query records with the same partner_id, posted, reconciled, and date < start_date
            domain = [
                ('date', '<', start_date),
                ('partner_id', '=', record.partner_id.id),
                ('parent_state', '=', 'posted'),
                ('amount_residual', '!=', 0),  # Ensure the move is posted
                ('account_id.reconcile', '=', True),         # Ensure the line is reconciled
            ]
            total_balance = self.env['account.move.line'].search(domain).mapped('balance')

            # Calculate the sum of balances
            record.pre_balance = sum(total_balance) 

    @api.depends('balance')
    def _compute_running_sum(self):
        running_total = 0
        for record in self:
            running_total += record.balance
            record.run_sum = running_total + record.pre_balance

    @api.depends('balance','run_sum')
    def _compute_initial_balance(self):
        for record in self:
            initial_running_total = record.run_sum - record.balance
            record.initial_balance = initial_running_total

