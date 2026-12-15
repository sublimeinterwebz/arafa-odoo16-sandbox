from odoo import models, fields, api, _
import json
from datetime import timedelta

class AccountMoveLineFilterWizard(models.TransientModel):
    _name = 'account.move.line.filter.wizard'
    _description = 'Account Move Line Filter Wizard'

    start_date = fields.Date(
        string='Start Date',
        default=lambda self: fields.Date.context_today(self) - timedelta(days=65)  # Uses self for context compatibility
    )
    end_date = fields.Date(
        string='End Date',
        default=lambda self: fields.Date.context_today(self)   # Subtract 100 days
    )
    partner_id = fields.Many2one('res.partner', string='Partner')
    account_id = fields.Many2one('account.account', string='Account')  # Optional filter by account
    from_account = fields.Boolean(string='From Account', readonly=True) 
    product_id = fields.Many2one('product.product', string="Product")
    from_product = fields.Boolean(string='From Product', readonly=True) 

    def apply_filter(self):
        # Get the action reference
        action = self.env.ref('accounting_pdf_reports.action_account_moves_ledger_partner').read()[0]
        domain = []

        # Build the domain based on provided start and end dates
        if self.start_date:
            domain.append(('date', '>=', self.start_date))
        if self.end_date:
            domain.append(('date', '<=', self.end_date))
        
        domain.append(('partner_id', '=', self.partner_id.id))

        # Initialize the context with existing context or as an empty dictionary
        context = action.get('context', {})
        #_logger.debug("Original context: %s", context)  # Log the original context

        if isinstance(context, str):
            try:
                context = json.loads(context.replace("'", '"'))  # Convert to dict if it is a string
            #    _logger.debug("Parsed context: %s", context)  # Log the parsed context
            except json.JSONDecodeError as e:
            #    _logger.error("JSONDecodeError: %s", e)  # Log any JSON parsing errors
                context = {}  # Fallback to an empty dict if parsing fails
        elif not isinstance(context, dict):
            context = {}  # Fallback to an empty dict if context is not a string or dict

        # Update the context with new values
        context.update({
            'journal_type': 'general',
            'search_default_posted': 1,
            'search_default_trade_payable': 1,
            'search_default_trade_receivable': 1,
            'search_default_unreconciled': 0,
            'start_date': self.start_date.strftime('%Y-%m-%d') if self.start_date else False,
            'end_date': self.end_date.strftime('%Y-%m-%d') if self.end_date else False,
        })

        # Assign the updated context back to the action
        action['context'] = json.dumps(context)  # Convert back to JSON string
        # Assign the updated domain to the action
        action['domain'] = domain
        action['limit'] = 1000

        return action
    
    def apply_filter_accounts(self):
        action = {
            'name': 'عناصر اليومية' if (self.env.lang or '').startswith('ar') else _('Journal Items'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move.line',
            'view_mode': 'tree,form',
            'target': 'current',
            'views': [
            (self.env.ref('acc_enhance.view_account_move_line_tree_cash').id, 'tree'),
            (False, 'form'),
            ],
        }

        domain = []

        if self.start_date:
            domain.append(('date', '>=', self.start_date))
        if self.end_date:
            domain.append(('date', '<=', self.end_date))

        if self.account_id:
            domain.append(('account_id', '=', self.account_id.id))

        # Only show posted entries
        domain.append(('move_id.state', '=', 'posted'))

        action['domain'] = domain
        action['limit'] = 1000

        # Process and update context with additional values including start_date and end_date
        context = action.get('context', {})
        if isinstance(context, str):
            try:
                context = json.loads(context.replace("'", '"'))
            except json.JSONDecodeError:
                context = {}
        elif not isinstance(context, dict):
            context = {}

        context.update({
            'start_date': self.start_date.strftime('%Y-%m-%d') if self.start_date else False,
            'end_date': self.end_date.strftime('%Y-%m-%d') if self.end_date else False,
        })

        action['context'] = json.dumps(context)
        return action
    
    def apply_filter_stockmoves(self):
        self.ensure_one()

        action = self.env.ref('stock.stock_move_line_action').read()[0]

        domain = [
            ('product_id', '=', self.product_id.id),
            ('state', '=', 'done'),
        ]

        if self.start_date:
            domain.append(('date', '>=', self.start_date))
        if self.end_date:
            domain.append(('date', '<=', self.end_date))

        action.update({
            'domain': domain,
            'context': {
                'start_date': self.start_date.strftime('%Y-%m-%d') if self.start_date else False,
                'end_date': self.end_date.strftime('%Y-%m-%d') if self.end_date else False,
            },
            'views': [(self.env.ref('stock.view_move_line_tree').id, 'tree')],
            'view_mode': 'tree',
            'default_order': 'date asc',
        })

        return action
    
class ResPartner(models.Model):
    _inherit = "res.partner"

    def open_filter_wizard(self):
        """Open the wizard for filtering journal items."""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Filter Journal Items',
            'res_model': 'account.move.line.filter.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_partner_id': self.id,  # Pass the active partner ID to the wizard
                'default_from_account': False,  # Add this flag
            },
        }

class AccountAccount(models.Model):
    _inherit = "account.account"

    def open_filter_wizard_2(self):
        """Open the wizard for filtering journal items for a specific account."""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Filter Journal Items',
            'res_model': 'account.move.line.filter.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_id': self.id,  # Pass the active account ID to the wizard
                'default_from_account': True,  # Add this flag
            },
        }

class ProductProduct(models.Model):
    _inherit = 'product.product'

    def open_filter_stock_moves_wizard(self):
        """Open the wizard for filtering stock move lines for this product."""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Filter Stock Moves',
            'res_model': 'account.move.line.filter.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_product_id': self.id,
                'default_from_product': True,
            },
        }
    
