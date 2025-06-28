from odoo import models, fields, api

class ManufactureOrderLinesIn(models.Model):
    _name = 'manufacture.order.lines.in'
    _description = 'Manufactured Products'

    product_id = fields.Many2one('product.product', string="Product Variant", required=True)
    expected_qty = fields.Float(string="Expected Quantity", required=True)
    received_qty = fields.Float(string="Received Quantity")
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


    @api.depends('expected_qty', 'cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = record.expected_qty * record.cost
