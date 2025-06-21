from odoo import models, fields, api

class ManufactureOrder(models.Model):
    _name = 'manufacture.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Manufacture Order'

    order_name = fields.Char(string="Number", required=True, copy=False, readonly=True, default='New')
    custom_id = fields.Integer(string="Custom ID")
    order_date = fields.Date(string="Order Date", default=fields.Date.today)
    description = fields.Text(string="Description")
    responsible_user_id = fields.Many2one('res.users', string="Responsible User")

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('cancelled', 'Cancelled'),
            ('in_progress', 'In Progress'),
            ('finalized', 'Finalized')
        ], 
        
        string="State", 
        default='draft'
    )

    material_cost = fields.Float(string="Material Cost")
    service_cost = fields.Float(string="Service Cost")
    other_cost = fields.Float(string="Other Costs")
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True)

    lines_in_ids = fields.One2many(
        'manufacture.order.lines.in',
        'mo_id',
        string="Manufactured Items"
    )

    lines_out_ids = fields.One2many(
        'manufacture.order.lines.out',
        'mo_id',
        string="Raw Materials"
    )

    service_lines_ids = fields.One2many(
        'manufacture.order.lines.service',
        'mo_id',
        string="Manufacturing Services"
    )

    @api.depends('material_cost', 'service_cost', 'other_cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = (
                (record.material_cost or 0.0) +
                (record.service_cost or 0.0) +
                (record.other_cost or 0.0)
            )

    @api.model
    def create(self, vals):
        if vals.get('order_name', 'New') == 'New':
            vals['order_name'] = self.env['ir.sequence'].next_by_code('manufacture.order') or 'New'
        return super(ManufactureOrder, self).create(vals)