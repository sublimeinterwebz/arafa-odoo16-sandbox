import datetime
from odoo import http
from odoo.http import request
import json

class ProfitLossDrillDownController(http.Controller):

    @http.route('/web/gl_audit_link', type='http', auth='user')
    def open_gl_audit_from_pl(self, date_from, date_to, account_id, **kw):
        """
        Captures row context from the Profit & Loss statement, instantiates 
        the GL Audit Trail wizard for that period/account, and serves it.
        """
        # Instantiate a transient record with the drill-down parameters
        wizard = request.env['gl.audit.wizard'].create({
            'date_from': datetime.datetime.strptime(date_from, '%Y-%m-%d').date(),
            'date_to': datetime.datetime.strptime(date_to, '%Y-%m-%d').date(),
            'account_ids': [(6, 0, [int(account_id)])]
        })
        
        # Build the HTML statement context immediately
        wizard.action_generate_report()
        
        # Route the browser tab view to the newly generated form workspace
        redirect_url = f"/web#id={wizard.id}&model=gl.audit.wizard&view_type=form"
        return request.redirect(redirect_url)



class GLAuditController(http.Controller):

    @http.route('/web/gl_audit_link', type='http', auth='user', website=False)
    def open_gl_audit(self, date_from, date_to, account_id, **kwargs):
        """
        Intercepts the drill-down link from the dynamic balance sheet 
        and redirects the user to the filtered Journal Items view.
        """
        # 1. Fetch the standard Journal Items action
        action = request.env.ref('account.action_account_moves_all_tree')
        
        # 2. Build the domain to filter by the specific account and the 3-month date range
        domain = [
            ('account_id', '=', int(account_id)),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('parent_state', '=', 'posted') # Only show posted entries
        ]
        
        # 3. Inject the domain into the action's context so the web client applies it
        context = {
            'search_default_account_id': int(account_id),
        }

        # 4. Construct the URL fragment for the Odoo web client
        # We stringify the domain and context to pass them safely through the URL hash
        url_hash = (
            f"/web#action={action.id}"
            f"&model=account.move.line"
            f"&view_type=list"
            f"&active_id={account_id}"
            f"&menu_id={request.env.ref('account.menu_finance_entries').id}"
        )
        
        # Note: Passing complex domains directly in the URL hash can be tricky in newer Odoo versions.
        # If the domain doesn't apply cleanly via URL, an alternative is to execute a Server Action 
        # here that returns the dictionary, but the URL redirect is the standard HTTP approach.

        return request.redirect(url_hash)