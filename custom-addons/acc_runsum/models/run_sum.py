from odoo import models, fields, api

class Ledger_RS(models.Model):
    _inherit = 'account.move.line'

    run_sum=fields.Float(string='Running Sum', compute="_compute_running_sum", store=False)

    @api.depends('balance')
    def _compute_running_sum(self):
        running_total = 0
        for record in self:
            running_total += record.balance
            record.run_sum = running_total

   