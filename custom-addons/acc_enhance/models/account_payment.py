from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
import json
import base64
import logging
from odoo.exceptions import UserError
from datetime import datetime

_logger = logging.getLogger(__name__)

SKIP_CTX = {
    'skip_account_move_synchronization': True,
    'force_skip_move_sync': True,
    'check_move_validity': False,
    # optional extras, some addons check different keys:
    'skip_payment_reconciliation': True,
    'skip_move_synchronization': True,
}

class AccountPayment(models.Model):
    _inherit = "account.payment"

    payment_type = fields.Selection(
        selection_add=[('internal', 'Internal Transfer')],
        ondelete={'internal': 'set default'}
    )
    
    partner_id_2 = fields.Many2one(
        comodel_name='res.partner',
        string="Customer/Vendor Duplicate",
        store=True,
        compute='_compute_partner_id_duplicate',
        inverse='_inverse_partner_id_duplicate',
        tracking=True,
    )

    partner_ledger_balance = fields.Monetary(
        string='Partner Balance',
        compute='_compute_partner_ledger_balance',
        store=True, 
        help='Calculates the current posted ledger balance.'
    )

    balance_after_payment = fields.Monetary(
        string='Balance After Payment',
        compute='_compute_balance_after_payment',
        store=False,
        help='Calculated using the stored partner_ledger_balance field.'
    )

    @api.depends('partner_ledger_balance', 'amount', 'payment_type', 'partner_type')
    def _compute_balance_after_payment(self):
        for payment in self:
            current_bal = payment.partner_ledger_balance

            if payment.payment_type == 'inbound':
                payment.balance_after_payment = current_bal - payment.amount
            elif payment.payment_type == 'outbound':
                payment.balance_after_payment = current_bal + payment.amount
            else:
                payment.balance_after_payment = 0


    @api.depends('partner_id', 'company_id')
    def _compute_partner_ledger_balance(self):
        for payment in self:
            # Extract the real database ID to prevent silent failures in the UI onchange environment (NewId)
            partner_id = payment.partner_id._origin.id or payment.partner_id.id
            company_id = payment.company_id._origin.id or payment.company_id.id or self.env.company.id

            if partner_id:
                domain = [
                    ('partner_id', '=', partner_id),
                    ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable']),
                    ('parent_state', '=', 'posted'),
                    ('company_id', '=', company_id)
                ]
                
                result = self.env['account.move.line'].read_group(
                    domain,
                    ['balance:sum'],
                    []
                )
                
                payment.partner_ledger_balance = result[0]['balance'] if result else 0.0
            else:
                payment.partner_ledger_balance = 0.0

    @api.depends('partner_id')
    def _compute_partner_id_duplicate(self):
        for rec in self:
            rec.partner_id_2 = rec.partner_id

    def _inverse_partner_id_duplicate(self):
        for rec in self:
            rec.partner_id = rec.partner_id_2

    @api.onchange('payment_type')
    def _onchange_payment_type(self):
        if self.payment_type == 'outbound':
            is_manager = self.env.user.has_group('account.group_account_manager')
            can_pay_vendors = self.env.user.has_group('acc_enhance.group_allow_vendor_payments')
            
            if not (is_manager or can_pay_vendors):
                self.payment_type = False
                return {
                    'warning': {
                        'title': _("Not Allowed"),
                        'message': _("You are not allowed to select Send (Outbound) payments."),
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

    destination_account_id = fields.Many2one(
        comodel_name='account.account',
        string='Destination Account',
        store=True, readonly=False,
        compute='_compute_destination_account_id',
        domain="[ ]",
        check_company=True
    )

    posted_at = fields.Datetime(
        string='Posted At',
        default=lambda self: fields.Datetime.now(),
    )

    @api.depends('partner_id', 'journal_id', 'destination_journal_id', 'payment_type')
    def _compute_is_internal_transfer(self):
        for payment in self:
            if payment.payment_type == 'internal':
                payment.is_internal_transfer = True
            else:
                payment.is_internal_transfer = (
                    payment.partner_id
                    and payment.partner_id == payment.journal_id.company_id.partner_id
                    and payment.destination_journal_id
                )


    @api.onchange('payment_type')
    def _onchange_payment_type_internal(self):
        """Ensure instant UI update on form view"""
        for record in self:
            record.is_internal_transfer = (record.payment_type == 'internal')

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

        # Default domain for customer payments (YOUR ORIGINAL LOGIC)
        domain = [
            ("partner_type", "=", "customer"),
        ]

        # Apply dynamic filtering by allowed journals if needed (YOUR ORIGINAL LOGIC)
        if not self.env.user.has_group(allow_all_xmlid):
            allowed_journal_ids = self.env.user.allowed_journal_ids.mapped("journal_id").ids
            if allowed_journal_ids:
                domain.append(("journal_id", "in", allowed_journal_ids))
            else:
                domain.append(("id", "=", 0))  # No access

        action = {
            "type": "ir.actions.act_window",
            "name": _("Customer Payments (Dynamic)"),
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
                # REMOVED: search_default_inbound_filter: 0
                # REMOVED: search_default_outbound_filter: 0
                # REMOVED: search_disable_custom_filters: True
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
    def action_customer_payments_dynamic2(self):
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
            "name": _("Customer Payments (Dynamic)"),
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
            "name": _("Vendor Payments (Dynamic)"),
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

    unreconciled_amount_3 = fields.Monetary(
        string="Stored UnReconciled Amount",
        compute="_compute_unreconciled_amount_3",
        store=True,
        currency_field="currency_id",
    )

    @api.depends('unreconciled_amount_2')
    def _compute_unreconciled_amount_3(self):
        for pay in self:
            pay.unreconciled_amount_3 = pay.unreconciled_amount_2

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
        if not (payment.payment_type == 'inbound' and payment.partner_type == 'customer' and payment.state == 'posted'):
            raise UserError("This action can only be performed on Posted Customer Payments (inbound).")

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
    
    def action_post1(self):
        ''' draft -> posted '''
        self.move_id._post(soft=False)


    def action_post0(self):
        """Extend the standard post behavior to handle linked return payments."""
             
        res = self.action_post1()

        for payment in self:

            if not payment.is_internal_transfer and not payment.partner_id:
                raise ValidationError(_(
                    "Missing Customer/Vendor! \n\n"
                    "The Partner field is required for payments that are not internal transfers. "
                    "Please select a partner before posting."
                ))

            payment.posted_at = fields.Datetime.now()
            # ✅ If this payment is a return (linked to another payment)

            # 🟢 Handle internal transfers
            if payment.payment_type == 'internal':
                payment.write({
                    'partner_id': False,
                    'destination_account_id': False,
                })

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
    
    @api.model_create_multi
    def create(self, vals_list):
        """
        Create with skip context if any incoming vals indicate a payment that would
        otherwise trigger the receivable/payable validation:
          - destination_account_id is set and its account_type is not receivable/payable
          - partner_id is not set
        """
        # Quick pre-check: if none of the vals include destination_account_id or explicitly set partner_id, do normal create
        for vals in vals_list:
            # If partner explicitly provided and truthy -> normal path
            if vals.get('partner_id'):
                continue
            # If destination_account_id provided, we want to skip sync at create time
            if vals.get('destination_account_id'):
                return super(AccountPayment, self.with_context(**SKIP_CTX)).create(vals_list)
        # Fallback: normal create
        return super(AccountPayment, self).create(vals_list)

    def write(self, vals):
        """
        Write with skip context when updating records that (after the write) will have:
          - no partner (partner_id is False)
          - a destination_account_id set and it's not a receivable/payable type
        We try to detect affected records and only use skip context when necessary.
        """
        # If nothing relevant is being changed, do a normal write
        if 'destination_account_id' not in vals and 'partner_id' not in vals:
            return super(AccountPayment, self).write(vals)

        # Determine which records will require skipping the sync
        to_skip = self.filtered(lambda r: True)  # start with all, then filter
        # Evaluate post-write partner presence:
        def will_have_no_partner(rec):
            if 'partner_id' in vals:
                return not bool(vals.get('partner_id'))  # if vals sets partner to False/0 -> no partner
            return not bool(rec.partner_id)

        def will_have_destination(rec):
            if 'destination_account_id' in vals:
                return bool(vals.get('destination_account_id'))
            return bool(rec.destination_account_id)

        to_skip = self.filtered(lambda r: will_have_no_partner(r) and will_have_destination(r))

        if to_skip:
            return super(AccountPayment, self.with_context(**SKIP_CTX)).write(vals)

        return super(AccountPayment, self).write(vals)
    
    def action_force_post_any_account2(self):
        move_ctx = {
            'skip_account_move_synchronization': True,
            'force_skip_move_sync': True,
            'check_move_validity': False,
            'tracking_disable': True,
            'skip_payment_reconciliation': True,
            'skip_move_synchronization': True,
        }

        for payment in self:
            if payment.state != 'draft':
                raise UserError(_("Only a draft payment can be posted."))

            if not payment.destination_account_id:
                raise UserError(_("Please set a destination account before posting."))

            journal = payment.journal_id
            if not journal or not journal.default_account_id:
                raise UserError(_("The journal '%s' must have a default debit/credit account set.") % journal.name)

            amount = payment.amount
            if not amount or amount == 0:
                raise UserError(_("Cannot post a payment with zero amount."))

            cash_account = journal.default_account_id
            dest_account = payment.destination_account_id

            # Prepare the custom lines
            if payment.payment_type == 'outbound':
                line_ids = [
                    (0, 0, {'name': payment.name or 'Payment', 'account_id': dest_account.id, 'debit': amount, 'credit': 0.0}),
                    (0, 0, {'name': payment.name or 'Payment', 'account_id': cash_account.id, 'debit': 0.0, 'credit': amount}),
                ]
            else:
                line_ids = [
                    (0, 0, {'name': payment.name or 'Payment', 'account_id': cash_account.id, 'debit': amount, 'credit': 0.0}),
                    (0, 0, {'name': payment.name or 'Payment', 'account_id': dest_account.id, 'debit': 0.0, 'credit': amount}),
                ]

            # --- THE FIX: USE THE EXISTING MOVE IF IT EXISTS ---
            move = payment.move_id
            
            if move:
                # 1. Clean out the existing draft lines
                move.with_context(**move_ctx).line_ids.unlink()
                # 2. Update the existing move with our new lines and info
                move.with_context(**move_ctx).write({
                    'date': payment.date,
                    'ref': payment.ref or payment.name,
                    'line_ids': line_ids,
                })
            else:
                # Fallback: create only if for some reason Odoo didn't make one
                move_vals = {
                    'move_type': 'entry',
                    'journal_id': journal.id,
                    'date': payment.date,
                    'ref': payment.ref or payment.name,
                    'line_ids': line_ids,
                }
                move = self.env['account.move'].with_context(**move_ctx).create(move_vals)

            # Post the move
            move.with_context(**move_ctx).action_post()

            # Link and set state
            partner_type = 'customer' if payment.payment_type == 'inbound' else 'supplier'
            payment.sudo().with_context(**move_ctx).write({
                'move_id': move.id,
                'state': 'posted',
                'destination_account_id': dest_account.id,
                'partner_type': partner_type,
            })

        return True
    
    def action_force_post_any_account(self):
        move_ctx = {
            'skip_account_move_synchronization': True,
            'force_skip_move_sync': True,
            'check_move_validity': False,
            'tracking_disable': True,
            'skip_payment_reconciliation': True,
            'skip_move_synchronization': True,
        }

        for payment in self:
            if payment.state != 'draft':
                raise UserError(_("Only a draft payment can be posted."))

            if not payment.destination_account_id:
                raise UserError(_("Please set a destination account before posting."))

            journal = payment.journal_id
            if not journal or not journal.default_account_id:
                raise UserError(_("The journal '%s' must have a default debit/credit account set.") % journal.name)

            amount = payment.amount
            if not amount or amount == 0:
                raise UserError(_("Cannot post a payment with zero amount."))

            cash_account = journal.default_account_id
            dest_account = payment.destination_account_id

            # --- LABEL LOGIC ---
            # We combine the Memo (ref) and the Destination Account Name
            memo = payment.ref or payment.name or 'Payment'
            custom_label = f"{dest_account.display_name} - {memo}"

            # Prepare the custom lines
            if payment.payment_type == 'outbound':
                line_ids = [
                    # Destination line
                    (0, 0, {'name': custom_label, 'account_id': dest_account.id, 'debit': amount, 'credit': 0.0}),
                    # Cash/Bank line
                    (0, 0, {'name': custom_label, 'account_id': cash_account.id, 'debit': 0.0, 'credit': amount}),
                ]
            else:
                line_ids = [
                    # Cash/Bank line
                    (0, 0, {'name': custom_label, 'account_id': cash_account.id, 'debit': amount, 'credit': 0.0}),
                    # Destination line
                    (0, 0, {'name': custom_label, 'account_id': dest_account.id, 'debit': 0.0, 'credit': amount}),
                ]

            # --- THE FIX: USE THE EXISTING MOVE IF IT EXISTS ---
            move = payment.move_id
            
            if move:
                # 1. Clean out the existing draft lines
                move.with_context(**move_ctx).line_ids.unlink()
                # 2. Update the existing move with our new lines and info
                move.with_context(**move_ctx).write({
                    'date': payment.date,
                    'ref': payment.ref or payment.name,
                    'line_ids': line_ids,
                })
            else:
                # Fallback: create only if for some reason Odoo didn't make one
                move_vals = {
                    'move_type': 'entry',
                    'journal_id': journal.id,
                    'date': payment.date,
                    'ref': payment.ref or payment.name,
                    'line_ids': line_ids,
                }
                move = self.env['account.move'].with_context(**move_ctx).create(move_vals)

            # Post the move
            move.with_context(**move_ctx).action_post()

            # Link and set state
            partner_type = 'customer' if payment.payment_type == 'inbound' else 'supplier'
            payment.sudo().with_context(**move_ctx).write({
                'move_id': move.id,
                'state': 'posted',
                'destination_account_id': dest_account.id,
                'partner_type': partner_type,
            })

        return True
    
    @api.depends('journal_id', 'payment_type', 'payment_method_line_id')
    def _compute_outstanding_account_id(self):
        for pay in self:
            if pay.payment_type == 'inbound':
                pay.outstanding_account_id = (
                    pay.payment_method_line_id.payment_account_id
                    or pay.journal_id.company_id.account_journal_payment_debit_account_id
                    or pay.journal_id.default_account_id
                )
            elif pay.payment_type in ('outbound', 'internal'):
                pay.outstanding_account_id = (
                    pay.payment_method_line_id.payment_account_id
                    or pay.journal_id.company_id.account_journal_payment_credit_account_id
                    or pay.journal_id.default_account_id
                )
            else:
                pay.outstanding_account_id = False

    def _prepare_move_line_default_vals(self, write_off_line_vals=None):
        """Prepare default account.move.line values for the current payment."""
        self.ensure_one()
        write_off_line_vals = write_off_line_vals or {}

        if not self.outstanding_account_id:
            raise UserError(_(
                "You can't create a new payment without an outstanding payments/receipts account set "
                "either on the company or the %s payment method in the %s journal.",
                self.payment_method_line_id.name, self.journal_id.display_name))

        # Compute write-off totals.
        write_off_line_vals_list = write_off_line_vals or []
        write_off_amount_currency = sum(x['amount_currency'] for x in write_off_line_vals_list)
        write_off_balance = sum(x['balance'] for x in write_off_line_vals_list)

        # ----------------------------------------------------
        # Handle liquidity amount direction per payment type
        # ----------------------------------------------------
        if self.payment_type == 'inbound':
            liquidity_amount_currency = self.amount
        elif self.payment_type == 'outbound':
            liquidity_amount_currency = -self.amount
        elif self.payment_type == 'internal':
            # Treat internal like an internal transfer — same as outbound,
            # since you’re sending funds from one journal to another.
            liquidity_amount_currency = -self.amount
        else:
            liquidity_amount_currency = 0.0

        liquidity_balance = self.currency_id._convert(
            liquidity_amount_currency,
            self.company_id.currency_id,
            self.company_id,
            self.date,
        )

        counterpart_amount_currency = -liquidity_amount_currency - write_off_amount_currency
        counterpart_balance = -liquidity_balance - write_off_balance
        currency_id = self.currency_id.id

        # Default line names
        liquidity_line_name = ''.join(x[1] for x in self._get_liquidity_aml_display_name_list())
        counterpart_line_name = ''.join(x[1] for x in self._get_counterpart_aml_display_name_list())

        # ----------------------------------------------------
        # Determine fallback accounts for internal transfers
        # ----------------------------------------------------
        liquidity_account = self.outstanding_account_id.id
        counterpart_account = self.destination_account_id.id

        if self.payment_type == 'internal':
            # Ensure both are set to valid accounts even if partner_id is False
            liquidity_account = liquidity_account or self.journal_id.default_account_id.id
            counterpart_account = counterpart_account or self.destination_journal_id.default_account_id.id

        # ----------------------------------------------------
        # Build the journal lines
        # ----------------------------------------------------
        line_vals_list = [
            {
                'name': liquidity_line_name,
                'date_maturity': self.date,
                'amount_currency': liquidity_amount_currency,
                'currency_id': currency_id,
                'debit': liquidity_balance if liquidity_balance > 0.0 else 0.0,
                'credit': -liquidity_balance if liquidity_balance < 0.0 else 0.0,
                'partner_id': self.partner_id.id,
                'account_id': liquidity_account,
            },
            {
                'name': counterpart_line_name,
                'date_maturity': self.date,
                'amount_currency': counterpart_amount_currency,
                'currency_id': currency_id,
                'debit': counterpart_balance if counterpart_balance > 0.0 else 0.0,
                'credit': -counterpart_balance if counterpart_balance < 0.0 else 0.0,
                'partner_id': self.partner_id.id,
                'account_id': counterpart_account,
            },
        ]

        return line_vals_list + write_off_line_vals_list
    
    def open_whatsapp(self):
        for record in self:
            if record.partner_id.mobile:
                url = f"https://wa.me/+2{record.partner_id.mobile}?text=Hello%20{record.partner_id.name},%20"
                return {
                    'type': 'ir.actions.act_url',
                    'url': url,
                    'target': 'new',
                }

    def _synchronize_from_moves(self, changed_fields):
        # If the user explicitly chose 'internal', we don't want 
        # the move synchronization to 'correct' it to 'outbound'.
        
        # Store the intended type
        intended_types = {pay.id: pay.payment_type for pay in self}
        
        super(AccountPayment, self)._synchronize_from_moves(changed_fields)
        
        for pay in self:
            if intended_types.get(pay.id) == 'internal':
                pay.payment_type = 'internal'

    def unlink(self):
        for payment in self:
            if payment.state != 'draft':
                raise UserError(_("You cannot delete a payment that is not in draft state. "
                                  "Please reset it to draft first if you have the permissions."))
        return super(AccountPayment, self).unlink()
        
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
                
    
            