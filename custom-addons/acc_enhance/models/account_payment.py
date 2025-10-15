from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
import json
import base64
import logging
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class AccountPayment(models.Model):
    _inherit = "account.payment"

    payment_type = fields.Selection(
        selection_add=[('internal_trans', 'Internal Transfer')],
        ondelete={'internal_trans': 'set default'}
    )

    @api.onchange('payment_type')
    def _onchange_payment_type(self):
        if self.payment_type == 'outbound' and not self.env.user.has_group('account.group_account_manager'):
            self.payment_type = False
            return {
                'warning': {
                    'title': "Not Allowed",
                    'message': "You are not allowed to select Send.",
                }
            }

    # Computed field
    is_internal_transfer = fields.Boolean(
        string="Is Internal Transfer",
        compute="_compute_is_internal_transfer",
        store=True,
        readonly=True,
    )

    return_id = fields.Many2one(
        'account.payment',
        string="Return of",
        help="The original customer payment this return belongs to.",
    )

    @api.onchange('payment_type')
    def _onchange_payment_type_internal(self):
        """Ensure instant UI update on form view"""
        for record in self:
            record.is_internal_transfer = (record.payment_type == 'internal_trans')

    unreconciled_amount = fields.Monetary(
        string='Unreconciled Amount',
        compute='_compute_unreconciled_amount',
        currency_field='currency_id',
        store=False
    )

    @api.depends('move_id.line_ids.amount_residual')
    def _compute_unreconciled_amount(self):
        for pay in self:
            residual_lines = pay.move_id.line_ids.filtered(
                lambda l: l.account_id.internal_group in ('asset_receivable', 'liability_payable')
            )
            pay.unreconciled_amount = sum(residual_lines.mapped('amount_residual'))
            
    @api.model
    def action_customer_payments_dynamic(self):
        """Return customer payments filtered by user's allowed journals unless they have full access"""
        allow_all_xmlid = "acc_enhance.group_allow_all_journals"

        # Default domain for customer payments
        domain = [
        #   ("payment_type", "=", "inbound"),
            ("partner_type", "=", "customer"),
        ]

        # Apply dynamic filtering by allowed journals if needed
        if not self.env.user.has_group(allow_all_xmlid):
            allowed_journal_ids = self.env.user.allowed_journal_ids.mapped("journal_id").ids
            if allowed_journal_ids:
                domain.append(("journal_id", "in", allowed_journal_ids))
            else:
                domain.append(("id", "=", 0))  # No access

        action = {
            "type": "ir.actions.act_window",
            "name": "Customer Payments (Dynamic)",
            "res_model": "account.payment",
            "view_mode": "tree,kanban,form,graph",
            "target": "current",
            "views": [
                (self.env.ref("account.view_account_payment_tree").id, "tree"),
                (False, "kanban"),
                (self.env.ref("account.view_account_payment_form").id, "form"),
                (False, "graph"),
            ],
            "domain": domain,
            "context": {
                "default_payment_type": "inbound",
                "default_partner_type": "customer",
                "search_default_inbound_filter": 0,
                "search_default_outbound_filter": 0,
                "search_disable_custom_filters": True,
            },
            "help": """
                <p class="o_view_nocontent_smiling_face">
                    Register a payment
                </p>
                <p>
                    Payments are used to register liquidity movements.
                </p>
            """,
        }
        return action
    
    @api.model
    def action_vendor_payments_dynamic(self):
        """
        Return vendor payments dynamically filtered by user's allowed journals,
        unless the user has the 'acc_enhance.group_allow_all_journals' group.
        Includes context defaults for vendor payments.
        """
        allow_all_xmlid = "acc_enhance.group_allow_all_journals"

        # Default domain (no partner/payment type restriction)
        domain = []

        # Apply journal restriction only if user doesn't have full access
        if not self.env.user.has_group(allow_all_xmlid):
            allowed_journal_ids = self.env.user.allowed_journal_ids.mapped("journal_id").ids
            if allowed_journal_ids:
                domain.append(("journal_id", "in", allowed_journal_ids))
            else:
                # No journals assigned → restrict completely
                domain = [("id", "=", 0)]

        # Define action
        action = {
            "type": "ir.actions.act_window",
            "name": "Vendor Payments (Dynamic)",
            "res_model": "account.payment",
            "view_mode": "tree,kanban,form,graph",
            "target": "current",
            "views": [
                (self.env.ref("account.view_account_payment_tree").id, "tree"),
                (False, "kanban"),
                (self.env.ref("account.view_account_payment_form").id, "form"),
                (False, "graph"),
            ],
            "domain": domain,
            "context": {
                "default_payment_type": "outbound",     # Vendor payments
                "default_partner_type": "supplier",     # Suppliers only
                "search_default_outbound_filter": 1,    # Default search filter
            },
            "help": """
                <p class="o_view_nocontent_smiling_face">
                    Register a vendor payment
                </p>
                <p>
                    Payments are used to register liquidity movements to your suppliers.
                </p>
            """,
        }
        return action

    unreconciled_amount_2 = fields.Monetary(
        string="UnReconciled Amount",
        compute="_compute_partial_reconcile_amount",
        store=False,
        currency_field="currency_id",
    )
    
    returned_amount = fields.Monetary(string="Returned Amount")

    @api.depends('reconciled_invoice_ids', 'is_reconciled')
    def _compute_partial_reconcile_amount(self):
        """
        Compute the total reconciled amount for this payment across all
        related invoices using invoice_payments_widget data.
        """
        for pay in self:
            total = 0.0

            # set to zero if payment is fully reconciled 
            if pay.is_reconciled:
                pay.unreconciled_amount_2 = 0
                continue
            
            # set to full amount if no invoices are reconciled
            elif not pay.reconciled_invoice_ids:
                pay.unreconciled_amount_2 = pay.amount - pay.returned_amount
                continue

            for inv in pay.reconciled_invoice_ids:
                widget = inv.invoice_payments_widget
                if not widget or not isinstance(widget, dict):
                    continue

                for item in widget.get('content', []):
                    # Match only entries belonging to this payment
                    if item.get('account_payment_id') == pay.id:
                        total += float(item.get('amount', 0.0))

            pay.unreconciled_amount_2 = pay.amount - total - pay.returned_amount

    def action_return_payment(self):
        """Button method to create a return payment for unreconciled customer payments."""
        self.ensure_one()  # for safety — button should act on one record at a time

        payment = self

        # ✅ Ensure it’s a Customer Payment (inbound)
        if not (payment.payment_type == 'inbound' and payment.partner_type == 'customer'):
            raise UserError("This action can only be performed on Customer Payments (inbound).")

        # 🚫 Prevent running on already reconciled payments
        if payment.is_reconciled:
            raise UserError("This payment is already reconciled.")

        # 🧮 Validate unreconciled amount
        if not payment.unreconciled_amount_2 or payment.unreconciled_amount_2 <= 0:
            raise UserError("There is no unreconciled amount to return.")

        # 💸 Create the return payment
        return_payment_vals = {
            'partner_id': payment.partner_id.id,
            'amount': payment.unreconciled_amount_2,
            'payment_type': 'outbound',  # returning money to the customer
            'partner_type': 'customer',
            'journal_id': payment.journal_id.id,
            'ref': f"Return of {payment.ref or payment.name}",
            'date': fields.Date.today(),
            'return_id': payment.id,
        }
        return_payment = self.env['account.payment'].create(return_payment_vals)

        #  Return an action to open the newly created payment
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': return_payment.id,
            'target': 'current',
        }
    
    def action_post(self):
        """Extend the standard post behavior to handle linked return payments."""
        res = super().action_post()

        for payment in self:
            # ✅ If this payment is a return (linked to another payment)
            if payment.return_id:
                original_payment = payment.return_id

                # 🧾 Update the original payment record
                original_payment.write({
                    'is_reconciled': True,
                    'returned_amount': payment.amount + original_payment.returned_amount,
                })

                # 🔄 Force recomputation of residuals on related move lines
                if original_payment.move_id:
                    original_payment.move_id.line_ids._compute_amount_residual()

        return res
    
    def action_draft(self):
        """Prevent setting to draft if payment is a return or has returned amount."""
        for payment in self:
            if payment.return_id:
                raise UserError("You cannot reset a return payment to draft. Instead record a new payment.")
            if payment.returned_amount and payment.returned_amount > 0:
                raise UserError("You cannot reset a payment to draft if it has a returned amount. Create a new payment instead.")
        
        # ✅ Call the original action_draft logic for allowed records
        return super().action_draft()
    
    
class AccountPaymentMoveLine(models.Model):
    _inherit = "account.move.line"
    
    @api.depends(
        'debit', 'credit', 'amount_currency', 'account_id', 'currency_id',
        'company_id', 'matched_debit_ids', 'matched_credit_ids'
    )
    def _compute_amount_residual(self):
        # Run original computation first
        super()._compute_amount_residual()

        # Then apply the returned_amount adjustment
        for line in self:
            # ✅ Only apply on receivable lines
            if line.account_id.account_type != 'asset_receivable':
                continue

            payment = line.payment_id or line.move_id.payment_id
            if not payment:
                continue

            returned_amount = getattr(payment, 'returned_amount', 0.0)
            if returned_amount > 0 and payment.payment_type == 'inbound' and payment.partner_type == 'customer':
                line.amount_residual += payment.currency_id._convert(
                    returned_amount, line.company_currency_id, line.company_id, line.date
                )
                line.amount_residual_currency += returned_amount
                