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
            if move.team_id:
                move.team_employee_ids = move.team_id.employee_ids
            else:
                move.team_employee_ids = self.env['hr.employee']

    allowed_team_ids = fields.Many2many(
            'crm.team',
            compute="_compute_allowed_team_ids",
            store=False
        )

    @api.depends('invoice_user_id')
    def _compute_allowed_team_ids(self):
        for move in self:
            if move.invoice_user_id:
                move.allowed_team_ids = self.env['crm.team'].search([
                    ('member_ids', 'in', [move.invoice_user_id.id])
                ])
            else:
                move.allowed_team_ids = self.env['crm.team']


    @api.model
    def _default_team_id(self):
        teams = self.env['crm.team'].search([
            ('member_ids', 'in', [self.invoice_user_id.id])
        ], limit=1)

        return teams.id if teams else False

    team_id = fields.Many2one(
        'crm.team',
        string="Sales Team",
        domain="[('id', 'in', allowed_team_ids)]",
        default=_default_team_id
    )

    @api.onchange('invoice_user_id')
    def _onchange_invoice_user_id(self):
        if self.invoice_user_id:
            teams = self.env['crm.team'].search([
                ('member_ids', 'in', self.invoice_user_id.id)
            ], limit=1)
            self.team_id = teams.id if teams else False
        else:
            self.team_id = False