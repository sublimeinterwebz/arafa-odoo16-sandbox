from odoo import models, fields

class CrmTeamMember(models.Model):
    _inherit = 'crm.team.member'

    employee_id = fields.Many2one('hr.employee', string='Employee')
