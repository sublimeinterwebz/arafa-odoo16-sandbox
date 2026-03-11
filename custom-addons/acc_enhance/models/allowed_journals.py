from odoo import api, models, Command, fields, _
from odoo.tools.safe_eval import safe_eval

class AccountAccount(models.Model):
    _inherit = "account.account"

    related_journal_id = fields.One2many(
        "account.journal",
        "default_account_id",
        string="Related Journal",
        help="Journals that use this account as their default account."
    )
    
    journal_name = fields.Char(
        string="Journal",
        compute="_compute_journal_name",
        store=False
    )
    
    def _compute_journal_name(self):
        for account in self:
            if account.related_journal_id:
                account.journal_name = ", ".join(account.related_journal_id.mapped("name"))
            else:
                account.journal_name = ""


    def action_cash_on_hand(self):
        allow_all_xmlid = "acc_enhance.group_allow_all_journals"

        # Base domain: cash accounts
        domain = [('account_type', '=', 'asset_cash')]

        # Apply restriction only if user does NOT have the allow_all group
        if not self.env.user.has_group(allow_all_xmlid):
            allowed_journals = self.env.user.allowed_journal_ids.mapped("journal_id").ids
            if allowed_journals:
                domain.append(('related_journal_id', 'in', allowed_journals))
            else:
                domain.append(('id', '=', 0))  # no access

        # Build the action dictionary from scratch
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Cash on Hand Accounts'),  # <--- Wrap with _()
            'res_model': 'account.account',
            'view_mode': 'tree,form',
            'views': [(self.env.ref('acc_enhance.view_account_cash_on_hand_tree').id, 'tree'),
                    (False, 'form')],
            'domain': domain,
            'context': {'create': False},
        }
        return action

class UserAllowedJournal(models.Model):
    _name = "user.allowed.journal"
    _description = "User Allowed Journals"

    user_id = fields.Many2one(
        "res.users",
        string="User",
        required=True,
        ondelete="cascade",
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Allowed Journal",
        domain="[('type', 'in', ('bank','cash'))]",
        required=True,
        ondelete="cascade",
    )

    _sql_constraints = [
        (
            "user_journal_unique",
            "unique(user_id, journal_id)",
            "This journal is already assigned to the user.",
        )
    ]

class ResUsers(models.Model):
    _inherit = "res.users"

    allowed_journal_ids = fields.One2many(
        "user.allowed.journal",  # mapping model
        "user_id",               # FK field
        string="Allowed Journals",
    )

    allowed_journal_list = fields.Many2many(
        "account.journal",
        compute="_compute_allowed_journal_list",
        string="Allowed Journal List",
        store=False,
    )

    def _compute_allowed_journal_list(self):
        for user in self:
            user.allowed_journal_list = user.allowed_journal_ids.mapped("journal_id")

    def write(self, vals):
        res = super().write(vals)
        if "allowed_journal_ids" in vals:
            # Clear caches for each updated user
            for user in self:
                user.clear_caches()
                user.invalidate_cache()
        return res

class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    @api.depends('payment_type', 'company_id', 'can_edit_wizard')
    def _compute_available_journal_ids(self):
        allow_all_xmlid = "acc_enhance.group_allow_all_journals"
        for wizard in self:
            available_journals = self.env['account.journal']
            for batch in wizard._get_batches():
                available_journals |= wizard._get_batch_available_journals(batch)

            # Restrict if user does not have "allow all journals"
            if not wizard.env.user.has_group(allow_all_xmlid):
                allowed_journals = wizard.env.user.allowed_journal_ids.mapped("journal_id")
                if allowed_journals:
                    available_journals &= allowed_journals
                else:
                    available_journals = self.env['account.journal'].browse([])  # empty

            wizard.available_journal_ids = [Command.set(available_journals.ids)]

class AccountPayment(models.Model):
    _inherit = "account.payment"

    destination_journal_id = fields.Many2one(
        comodel_name='account.journal',
        string='Destination Journal',
        domain="[('type', 'in', ('bank','cash')), ('company_id', '=', company_id), ('id', '!=', journal_id), ('id', 'in', available_journal_ids)]",
        check_company=True,
    )
    
    payment_method_line_id = fields.Many2one('account.payment.method.line', string='Payment Method',
        readonly=False, copy=False,
        compute='_compute_payment_method_line_id',
        domain="[('id', 'in', available_payment_method_line_ids)]",
        help="Manual: Pay or Get paid by any method outside of Odoo.\n"
        "Payment Providers: Each payment provider has its own Payment Method. Request a transaction on/to a card thanks to a payment token saved by the partner when buying or subscribing online.\n"
        "Check: Pay bills by check and print it from Odoo.\n"
        "Batch Deposit: Collect several customer checks at once generating and submitting a batch deposit to your bank. Module account_batch_payment is necessary.\n"
        "SEPA Credit Transfer: Pay in the SEPA zone by submitting a SEPA Credit Transfer file to your bank. Module account_sepa is necessary.\n"
        "SEPA Direct Debit: Get paid in the SEPA zone thanks to a mandate your partner will have granted to you. Module account_sepa is necessary.\n")
    
    
    @api.depends('payment_type', 'company_id')
    def _compute_available_journal_ids(self):

        allow_all_xmlid = "acc_enhance.group_allow_all_journals"  # <-- replace with your module.group id

        for pay in self:
            # base domain: only cash/bank journals in the company
            journals = self.env['account.journal'].search([
                ('company_id', '=', pay.company_id.id),
                ('type', 'in', ('bank', 'cash'))
            ])

            # filter depending on payment type
            if pay.payment_type == 'inbound':
                available = journals.filtered(lambda j: j.inbound_payment_method_line_ids)
            elif pay.payment_type == 'outbound':
                available = journals.filtered(lambda j: j.outbound_payment_method_line_ids)
            else:  # transfer or unknown
                available = journals

            # check group and restrict if needed
            if not self.env.user.has_group(allow_all_xmlid):
                allowed = self.env.user.allowed_journal_ids.mapped("journal_id")
                if allowed:
                    available = available & allowed
                else:
                    available = self.env['account.journal']  # empty set

            # assign available journals
            pay.available_journal_ids = available

            # 🔑 fix: make sure selected journal is valid
            if pay.journal_id not in available:
                pay.journal_id = False
                #pay.journal_id = available[:1] or False
                
                available_methods = pay.journal_id._get_available_payment_method_lines(pay.payment_type)

                pay.payment_method_line_id = False
    