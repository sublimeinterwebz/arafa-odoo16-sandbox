from odoo import models, fields, api, _

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cn_deadline_days = fields.Integer(
        string="Credit Note Deadline (Days)",
        config_parameter='acc_enhance.cn_deadline_days',
        help="Number of days allowed to return products or reverse invoices."
    )