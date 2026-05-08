from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools import formatLang

class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    cust_invoice = fields.Boolean(compute = "_compute_cust_invoice" )

    def _selection_payment_difference_handling(self):
        """Modify selection field choices dynamically."""
        choices = [
            ('open', 'Keep open'),
            ('reconcile', 'Mark as fully paid'),
            ('discount', 'Fully Paid'),
        ]

        if self.env.context.get('cust_invoice'):
            # Remove 'reconcile' option if cust_invoice is True
            choices = [
            ('open', 'Keep open'),
            ('discount', 'Fully Paid'),
        ]
            
        return choices

    payment_difference_handling_2 = fields.Selection(
        selection=[
            ('open', 'Keep open'),
            ('discount', 'Fully Paid'),
        ],
        string="Payment Difference Handling",
        store=True,
        readonly=False,
        default = 'open'
    )

    @api.depends('early_payment_discount_mode', 'line_ids')
    def _compute_cust_invoice(self):
        for wizard in self:
            # Find related account.move (invoice) via move lines
            move = wizard.line_ids.mapped('move_id')

            # If the payment is from a customer invoice, make it true
            if move and any(m.move_type == 'out_invoice' for m in move):
                wizard.cust_invoice = True
        
            # Always use existing logic for other cases
            else:
                wizard.cust_invoice = False

    def action_create_payments_2(self):
        notification_msg = False
        
        for record in self:
            if record.cust_invoice and record.payment_difference_handling_2 == 'discount':
                
                # --- NEW FIX: Capture the ACTUAL amount the user wants to pay now ---
                original_payment_amount = record.amount

                # 1. FREEZE DATA
                stored_diff = record.payment_difference
                currency = record.currency_id
                
                # --- FIX 1 & 2: Safe Fetching & Historical Discount Memory ---
                # Safely extract the actual invoice records
                moves = record.line_ids.mapped('move_id').filtered(lambda m: m.is_invoice())
                
                # Note: You MUST add a Float field named 'accumulated_discount' to account.move
                past_discounts = sum(moves.mapped('accumulated_discount'))
                total_requested_discount = stored_diff + past_discounts
                
                # Calculate original total by adding past discounts back to the current amount_total
                invoice_total = sum(moves.mapped('amount_total')) + past_discounts
                
                # Security Limit Check
                user_limit = self.env.user.discount_limit
                max_allowed = (user_limit / 100) * invoice_total
                
                if total_requested_discount > max_allowed:
                    formatted_max = formatLang(self.env, max_allowed, currency_obj=currency)
                    raise UserError(_("Total discount (including past discounts) exceeds your limit. Max allowed total: %s") % formatted_max)
                # -------------------------------------------------------------

                # 2. IDENTIFY & UNRECONCILE
                invoice_lines = record.line_ids.filtered(lambda l: l.move_id.is_invoice())
                all_partials = invoice_lines.matched_debit_ids + invoice_lines.matched_credit_ids
                
                prev_payments = self.env['account.move.line']
                for partial in all_partials:
                    counterpart = partial.credit_move_id if partial.debit_move_id in invoice_lines else partial.debit_move_id
                    prev_payments |= counterpart

                if all_partials:
                    all_partials.unlink()
                    invoice_lines.move_id.invalidate_model(['amount_residual', 'amount_residual_signed'])

                # 3. DISTRIBUTE
                record.with_context(forced_payment_difference=stored_diff).distribute_payment_difference(amount=stored_diff)
                
                # --- FIX 2 (Update Tracker) ---
                # Store the successfully applied discount to the move for future tracking
                for move in moves:
                    move.accumulated_discount += stored_diff
                # ------------------------------

                # 4. FLUSH & RE-RECONCILE
                invoice_lines.move_id.flush_recordset()
                if prev_payments:
                    for line in invoice_lines:
                        try:
                            (line + prev_payments).reconcile()
                        except:
                            continue 
                
                # --- NEW FIX: Restore the user's intended payment amount ---
                record.amount = original_payment_amount

                # Prepare announcement string
                formatted_diff = formatLang(self.env, stored_diff, currency_obj=currency)
                notification_msg = _("A discount of %s was applied to the invoice.") % formatted_diff

        # 5. EXECUTE ORIGINAL PAYMENT CREATION
        res = super(AccountPaymentRegister, self).action_create_payments()

        # 6. RETURN WITH NOTIFICATION POPUP
        if notification_msg:
            action = {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Discount Applied'),
                    'message': notification_msg,
                    'sticky': False,
                    'type': 'success',
                }
            }
            if isinstance(res, dict):
                action['params']['next'] = res
            else:
                action['params']['next'] = {'type': 'ir.actions.act_window_close'}
            return action

        return res

    def distribute_payment_difference(self, amount=None):
        """Distributes payment difference across invoice lines based on their price_subtotal weight."""
        for wizard in self:
            move = wizard.line_ids.mapped('move_id').filtered(lambda m: m.is_invoice())
            if not move:
                continue

            # PRIORITY: 1. Passed amount argument, 2. Context, 3. Field value
            payment_diff = amount or self._context.get('forced_payment_difference') or wizard.payment_difference
            
            if not payment_diff:
                continue

            invoice_lines = move.invoice_line_ids.filtered(lambda l: l.price_subtotal > 0 and l.price_unit > 0)
            total_subtotal = sum(invoice_lines.mapped('price_subtotal'))
            
            if not total_subtotal:
                continue

            # --- FIX 3: Penny/Rounding Fix Tracker ---
            running_discount_total = 0.0
            line_count = len(invoice_lines)

            for i, line in enumerate(invoice_lines):
                if i == line_count - 1:
                    # Last line: Take the exact remainder to prevent 0.01 deficits or surpluses
                    discount_share = payment_diff - running_discount_total
                else:
                    weight = line.price_subtotal / total_subtotal
                    # Safely round the share to the currency's precision
                    currency = move.currency_id if move.currency_id else self.env.company.currency_id
                    discount_share = currency.round(payment_diff * weight)
                    running_discount_total += discount_share
                # -----------------------------------------

                # Use the 'tq' field as per your original logic
                denominator = line.tq * line.price_unit
                if denominator:
                    new_discount = 1 - ((line.price_subtotal - discount_share) / denominator)
                    new_discount = max(0, min(100, new_discount * 100))
                    line.discount = new_discount

            # Ensure the move (invoice) is recomputed and flushed after changes
            move._compute_amount()
            
            # Since you are in a wizard, we update the amount to match the new total
            wizard.amount = move.amount_total

    @api.constrains('amount')
    def _check_payment_amount(self):
        for wizard in self:
            invoice_total = sum(wizard.line_ids.mapped('move_id.amount_total'))  # Get total invoice amount
            if wizard.amount > invoice_total:
                raise ValidationError("The payment amount cannot be greater than the total invoice amount.")

    @api.depends('payment_difference_handling', 'company_id', 'payment_date')
    def _compute_write_off_account_id(self):
        super()._compute_write_off_account_id()
        for wizard in self:
            # Check if we are dealing with a Credit Note (out_refund) 
            # or if the payment difference needs a write-off
            if wizard.payment_difference_handling == 'reconcile':
                # Pull the Gain/Loss account from company settings
                # If difference > 0 it's usually a gain, if < 0 it's a loss
                if wizard.payment_difference > 0:
                    wizard.write_off_account_id = wizard.company_id.income_currency_exchange_account_id
                else:
                    wizard.write_off_account_id = wizard.company_id.expense_currency_exchange_account_id

                # If you have a specific 'hardcoded' account name for write-offs:
                # wizard.write_off_account_id = self.env['account.account'].search([
                #     ('code', '=', '706000'), ('company_id', '=', wizard.company_id.id)], limit=1)

    @api.model
    def default_get(self, fields_list):
        """ Sets the default account when the wizard first opens """
        res = super(AccountPaymentRegister, self).default_get(fields_list)
        
        active_ids = self._context.get('active_ids')
        if active_ids:
            invoices = self.env['account.move'].browse(active_ids)
            # Check if any selected record is a Credit Note
            if any(inv.move_type == 'out_refund' for inv in invoices):
                gain_account = self.env.company.account_journal_early_pay_discount_gain_account_id
                if gain_account:
                    res['write_off_account_id'] = gain_account.id
        return res

    writeoff_account_id = fields.Many2one(
        'account.account', 
        string="Difference Account", 
        copy=False, 
        domain="[('deprecated', '=', False), ('company_id', '=', company_id)]",
    )

    @api.model
    def default_get(self, fields_list):
        res = super(AccountPaymentRegister, self).default_get(fields_list)
        
        # Get the IDs of the invoices/bills being paid from the context
        active_ids = self._context.get('active_ids')
        if active_ids:
            records = self.env['account.move'].browse(active_ids)
            company = self.env.company
            
            # Logic for GAIN account: Vendor Bill (in_invoice) or Customer Credit Note (out_refund)
            if any(rec.move_type in ['in_invoice', 'out_refund'] for rec in records):
                res['writeoff_account_id'] = company.account_journal_early_pay_discount_gain_account_id.id
            
            # Logic for LOSS account: Customer Invoice (out_invoice) or Vendor Credit Note (in_refund)
            elif any(rec.move_type in ['out_invoice', 'in_refund'] for rec in records):
                res['writeoff_account_id'] = company.account_journal_early_pay_discount_loss_account_id.id
                
        return res

   