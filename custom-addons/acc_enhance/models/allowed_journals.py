from odoo import api, models, Command, fields

class AccountAccount(models.Model):
    _inherit = "account.account"

    related_journal_id = fields.One2many(
        "account.journal",
        "default_account_id",
        string="Related Journal",
        help="Journals that use this account as their default account."
    )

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