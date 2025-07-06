from odoo import models, fields, api

class ManufactureOrderLinesIn(models.Model):
    _name = 'manufacture.order.lines.in'
    _description = 'Manufactured Products'

    product_id = fields.Many2one('product.product', string="Product Variant", required=True)
    expected_qty = fields.Float(string="Expected Quantity", required=True)
    received_qty = fields.Float(string="Received Quantity")
    #received = fields.Boolean(string="Received?", default=False)
    picking_id = fields.Many2one('stock.picking', string="Stock Picking")
    warehouse_id = fields.Many2one('stock.warehouse', string="Warehouse", required=True)
    cost = fields.Float(string="Unit Cost")
    selling_price = fields.Float(
        string="Selling Price",
        related='product_id.price_after_discount',
        store=True,
        readonly=True
    )
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True)
    mo_id = fields.Many2one('manufacture.order', string="Manufacture Order")
    qf_value = fields.Float(
        string='Quantity Factor', 
        related='product_id.qf_value', 
        readonly=True, 
        store=True
    )
    state = fields.Selection(related='mo_id.state', store=False)

    @api.depends('received_qty', 'cost', 'qf_value')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = record.received_qty * record.cost * record.qf_value

