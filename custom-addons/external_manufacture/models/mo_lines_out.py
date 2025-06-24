from odoo import models, fields, api

class ManufactureOrderLinesOut(models.Model):
    _name = 'manufacture.order.lines.out'
    _description = 'Manufacture Order Lines Out'

    product_id = fields.Many2one('product.product', string="Product Variant", required=True)
    ordered_qty = fields.Float(string="Ordered Quantity", required=True)
    delivered_qty = fields.Float(string="Delivered Quantity")
    move_id = fields.Many2one('stock.picking', string="Stock Picking")
    cost = fields.Float(string="Unit Cost")
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True)
    warehouse_id = fields.Many2one('stock.warehouse', string="Warehouse")
    #location_id = fields.Many2one('stock.location', string="Location")
    date_dispatched = fields.Date(string="Date Dispatched")
    mo_id = fields.Many2one('manufacture.order', string="Manufacture Order")


    @api.depends('ordered_qty', 'cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = record.delivered_qty * record.cost

    @api.onchange('product_id')
    def _onchange_product_id_set_cost(self):
        for line in self:
            if line.product_id:
                line.cost = line.product_id.standard_price