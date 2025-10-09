from odoo import fields, models, api
from odoo.exceptions import ValidationError
import json
import base64
import logging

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
                pay.unreconciled_amount_2 = pay.amount
                continue

            for inv in pay.reconciled_invoice_ids:
                widget = inv.invoice_payments_widget
                if not widget or not isinstance(widget, dict):
                    continue

                for item in widget.get('content', []):
                    # Match only entries belonging to this payment
                    if item.get('account_payment_id') == pay.id:
                        total += float(item.get('amount', 0.0))

            pay.unreconciled_amount_2 = pay.amount - total
