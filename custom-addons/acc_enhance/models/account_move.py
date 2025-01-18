from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime

class AccountMove(models.Model):
    _inherit = 'account.move'

    invoice_date = fields.Date(default=fields.Date.today)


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

    count_records_before_start_date = fields.Integer(
        string='Count of Records',
        compute='_compute_count_records_before_start_date',
        store=False,
        help="Count of records with dates smaller than the start_date in the context."
    )



    @api.depends('date', 'partner_id')
    def _compute_count_records_before_start_date(self):
        for record in self:
            # Retrieve start_date from context or use a default
            start_date = self.env.context.get('start_date')  # Use a default if not in context

            # Ensure start_date is a date object
            if isinstance(start_date, str):
                start_date = datetime.strptime(start_date, '%Y-%m-%d').date()

            # Define the domain
            domain = [
                ('date', '<', start_date),
                ('partner_id', '=', record.partner_id.id),
                ('parent_state', '=', 'posted'),
                ('amount_residual', '!=', 0),  # Ensure the move is posted
                ('account_id.reconcile', '=', True),         # Ensure the line is reconciled
            ]

            # Count records matching the domain
            record.count_records_before_start_date = self.env['account.move.line'].search_count(domain)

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
