from odoo import models, fields, api

class ManufactureOrderLinesService(models.Model):
    _name = 'manufacture.order.lines.service'
    _description = 'Manufacture Order Lines Service'

    product_id = fields.Many2one(
        'product.product',
        string="Service Product",
        required=True,
        domain=[('detailed_type', '=', 'service')]
    )
    quantity = fields.Float(string="Quantity", required=True)
    vendor_id = fields.Many2one('res.partner', string="Vendor", domain=[('supplier_rank', '>', 0)])
    account_move_id = fields.Many2one('account.move', string="Vendor Bill")
    proportional_service = fields.Boolean(string="Proportional Service")
    cost = fields.Float(string="Unit Cost")
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True)
    mo_id = fields.Many2one('manufacture.order', string="Manufacture Order")


    @api.depends('quantity', 'cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = record.quantity * record.cost
