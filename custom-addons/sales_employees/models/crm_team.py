from odoo import models, fields

class CrmTeam(models.Model):
    _inherit = 'crm.team'

    employee_ids = fields.Many2many(
        'hr.employee',
        'crm_team_employee_rel',    # new join table
        'team_id', 'employee_id',
        string="Team Members",
        help="Employees assigned to this sales team"
    )
