from odoo import models, fields, api,exceptions, _   

class AccountMoveReversal(models.TransientModel):
    _inherit = 'account.move.reversal'

    def _get_refund_method_selection(self):
        options = [
            ('cancel', 'Full Refund'),
            ('modify', 'Full refund and new draft invoice'),
        ]
        # Only add 'refund' (Partial Credit Note) if they are an advisor
        if self.env.user.has_group('acc_enhance.group_allow_credit_notes'):
            options.append(('refund', 'Partial Refund (Credit Note)'))
        return options

    refund_method = fields.Selection(
        selection=_get_refund_method_selection, 
        string='Credit Method', 
        required=True
    )
    
    def reverse_moves_old(self):
        """ 
        1. Unreconcile and Cleanup.
        2. Execute Reversal.
        3. Update Origin.
        4. Post Credit Note and Reconcile with Original.
        """
        original_invoice_ids = self.move_ids.ids
        original_map = {move.id: move.name for move in self.move_ids}

        # --- 1. Cleanup & Unreconcile ---
        for move in self.move_ids:
            if move.is_invoice(include_receipts=True):
                reconciled_lines = move.line_ids.filtered(lambda l: l.reconciled)
                if reconciled_lines:
                    reconciled_lines.remove_move_reconcile()
            
            # Picking cleanup
            domain = ['|', ('id', '=', move.invoice_picking_id.id), ('origin', '=', move.name), ('state', 'not in', ('done', 'cancel'))]
            related_pickings = self.env['stock.picking'].search(domain)
            if related_pickings:
                related_pickings.unlink()
            move.invoice_picking_id = False
            move.picking_count = 0

        # --- 2. Execute Reversal ---
        res = super(AccountMoveReversal, self).reverse_moves()

        # --- 3. Post & Reconcile ---
        # Search for the newly created Credit Note (not the new draft invoice from 'modify')
        new_moves = self.env['account.move'].search([
            ('reversed_entry_id', 'in', original_invoice_ids),
            ('move_type', 'in', ('out_refund', 'in_refund')) # Only target the Credit Note
        ])

        for credit_note in new_moves:
            # Update Origin
            original_invoice = credit_note.reversed_entry_id
            credit_note.write({'invoice_origin': original_invoice.name})

            # A. Post the Credit Note if it is still in Draft
            if credit_note.state == 'draft':
                credit_note.action_post()

            # B. Reconcile with the original invoice
            # We find the 'receivable/payable' lines from both moves
            lines_to_reconcile = (credit_note + original_invoice).line_ids.filtered(
                lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable') 
                and not line.reconciled
            )
            
            if len(lines_to_reconcile) > 1:
                # This officially 'pays' the original invoice with the credit note
                lines_to_reconcile.reconcile()

        return res
    
    
    def reverse_moves(self):
        """ 
        Custom logic restricted to Customer Invoices (out_invoice).
        """
        # Filter only customer invoices for our custom logic
        customer_invoices = self.move_ids.filtered(lambda m: m.move_type == 'out_invoice')
        original_invoice_ids = customer_invoices.ids
        original_map = {move.id: move.name for move in customer_invoices}

        # --- 1. Cleanup & Unreconcile (Customer Invoices Only) ---
        for move in customer_invoices:
            # Unreconcile payments
            reconciled_lines = move.line_ids.filtered(lambda l: l.reconciled)
            if reconciled_lines:
                reconciled_lines.remove_move_reconcile()
            
            # Picking cleanup
            domain = [
                '|', ('id', '=', move.invoice_picking_id.id), 
                ('origin', '=', move.name), 
                ('state', 'not in', ('done', 'cancel'))
            ]
            related_pickings = self.env['stock.picking'].search(domain)
            if related_pickings:
                related_pickings.unlink()
            
            move.invoice_picking_id = False
            move.picking_count = 0

        # --- 2. Execute Standard Reversal (Always runs for all types) ---
        res = super(AccountMoveReversal, self).reverse_moves()

        # --- 3. Post & Reconcile (Only if we have Customer Invoices) ---
        if original_invoice_ids:
            new_moves = self.env['account.move'].search([
                ('reversed_entry_id', 'in', original_invoice_ids),
                ('move_type', '=', 'out_refund') # Customer Credit Note
            ])

            for credit_note in new_moves:
                original_invoice = credit_note.reversed_entry_id
                credit_note.write({'invoice_origin': original_invoice.name})

                if credit_note.state == 'draft':
                    credit_note.action_post()

                # Reconcile lines
                lines_to_reconcile = (credit_note + original_invoice).line_ids.filtered(
                    lambda line: line.account_id.account_type == 'asset_receivable' 
                    and not line.reconciled
                )
                
                if len(lines_to_reconcile) > 1:
                    lines_to_reconcile.reconcile()

        return res