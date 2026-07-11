from odoo import models, fields

# models/res_company.py
class ResCompany(models.Model):
    _inherit = 'res.company'

    external_manufacturing_expense_account_id = fields.Many2one(
        'account.account',
        string='External Manufacturing Expense Account',
        domain=[('account_type', '=', 'expense')],
    )

    external_manufacturing_offset_account_id = fields.Many2one(
        'account.account',
        string='Inventory Offset Account',
        domain=[('account_type', '=', 'asset_current')],
    )

    external_manufacturing_service_account_id = fields.Many2one(
        'account.account',
        string='Manufacturing Service Account',
        domain=[('account_type', '=', 'expense')],
    )


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    external_manufacturing_expense_account_id = fields.Many2one(
        related='company_id.external_manufacturing_expense_account_id',
        readonly=False,
    )

    external_manufacturing_offset_account_id = fields.Many2one(
        related='company_id.external_manufacturing_offset_account_id',
        readonly=False,
    )

    external_manufacturing_service_account_id = fields.Many2one(
        related='company_id.external_manufacturing_service_account_id',
        readonly=False,
    )