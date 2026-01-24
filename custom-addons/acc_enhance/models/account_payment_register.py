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

    def distribute_payment_difference(self):
        """Distributes payment difference across invoice lines based on their price_subtotal weight."""
        for wizard in self:
            move = wizard.line_ids.mapped('move_id')  # Get the related account.move (invoice)
            if not move or move.move_type not in ('out_invoice', 'in_invoice'):
                continue  # Ensure it's an invoice before proceeding

            payment_diff = wizard.payment_difference
            if not payment_diff:
                continue  # No difference to distribute

            invoice_lines = move.invoice_line_ids.filtered(lambda l: l.price_subtotal > 0 and l.price_unit > 0)

            total_subtotal = sum(invoice_lines.mapped('price_subtotal'))
            if not total_subtotal:
                continue  # Avoid division by zero

            for line in invoice_lines:
                weight = line.price_subtotal / total_subtotal
                discount_share = payment_diff * weight  # Each line's share of payment difference

                # Adjust discount calculation
                new_discount = 1 - ((line.price_subtotal - discount_share) / (line.tq * line.price_unit))
                new_discount = max(0, min(100, new_discount * 100))

                line.discount = new_discount  # Update the discount field

            # Ensure the move (invoice) is recomputed after changes
            move._compute_amount()

            # Update the payment register's amount field with the new invoice total
            wizard.amount = move.amount_total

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
        """ Run distribute_payment_difference first if conditions are met, then the original method """
        for record in self:
            if record.cust_invoice and record.payment_difference_handling_2 == 'discount':
                 # Get the logged-in user's discount limit
                user_discount_limit = self.env.user.discount_limit

                # Get the total amount from the related invoice
                invoice_total = sum(record.line_ids.mapped('move_id.amount_total'))
                max_allowed_discount = (user_discount_limit / 100) * invoice_total

                formatted_discount = formatLang(self.env, max_allowed_discount, currency_obj=record.currency_id)

                # Check if the payment difference exceeds the allowed discount limit
                if record.payment_difference > max_allowed_discount:
                    raise UserError(_(
                        "Discount cannot exceed your approved limit.\n\n"
                        "Your allowed limit: %s" % formatted_discount
                    ))

                # If within limit, proceed with distributing payment difference
                record.distribute_payment_difference()
        
        # Call the original method
        return super().action_create_payments()
    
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

   