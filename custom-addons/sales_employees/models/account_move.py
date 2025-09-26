from odoo import models, fields, api

class AccountMove(models.Model):
    _inherit = 'account.move'

    employee_id = fields.Many2one(
        'hr.employee',
        string="Employee",
        domain="[('id', 'in', team_employee_ids)]"
    )

    team_employee_ids = fields.Many2many(
        'hr.employee',
        compute="_compute_team_employee_ids",
        store=False
    )

    @api.depends('team_id')
    def _compute_team_employee_ids(self):
        for move in self:
            move.team_employee_ids = move.team_id.employee_ids if move.team_id else self.env['hr.employee'].search([])

    @api.model
    def _default_team_id(self):
        # check group directly, not through a computed field
        if self.env.user.has_group("sales_employees.group_allow_salesteams"):
            return False
        else:
            team = self.env['crm.team'].search([('member_ids', 'in', [self.env.user.id])], limit=1)
            return team.id if team else False
            
    team_id = fields.Many2one(
        'crm.team',
        string="Sales Team",
        domain="[('id', 'in', allowed_team_ids)]",
        default=_default_team_id
    )
            
    allowed_team_ids = fields.Many2many(
        'crm.team',
        compute="_compute_allowed_team_ids",
        store=False
    )

    @api.depends('invoice_user_id')
    def _compute_allowed_team_ids(self):
        all_teams = self.env['crm.team'].search([])
        for move in self:
            if self.env.user.has_group("sales_employees.group_allow_salesteams"):
                move.allowed_team_ids = all_teams
            else:
                move.allowed_team_ids = (
                    self.env['crm.team'].search([('member_ids', 'in', [move.invoice_user_id.id])])
                    if move.invoice_user_id else self.env['crm.team']
                )
                
    
