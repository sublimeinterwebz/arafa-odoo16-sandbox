from odoo import models, fields, api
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
            'search_default_unreconciled': 1,
            'start_date': self.start_date.strftime('%Y-%m-%d') if self.start_date else False,
            'end_date': self.end_date.strftime('%Y-%m-%d') if self.end_date else False,
        })

        # Assign the updated context back to the action
        action['context'] = json.dumps(context)  # Convert back to JSON string
        #_logger.debug("Updated context: %s", action['context'])  # Log the updated context

        # Assign the updated domain to the action
        action['domain'] = domain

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
            },
        }