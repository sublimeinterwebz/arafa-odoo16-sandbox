from odoo import models, fields

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'


    external_manufacturing_expense_account_id = fields.Many2one(
        'account.account',
        string='Expense Account',
        domain="[('account_type', '=', 'expense')]",
        help='This account will reflect value or inventory losses during manufacturing when finished goods cost less than expected.'
    )


    external_manufacturing_offset_account_id = fields.Many2one(
        'account.account',
        string='Inventory Offset Account',
        config_parameter='stock.external_manufacturing_offset_account_id',
        domain="[('account_type', '=', 'asset_current')]",
        help='This account will reflect the value of disptached items thats being externally manufactured goods.'
    )
