from odoo import models, fields, api

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    running_qty = fields.Float(string="Running Qty", compute="_compute_running_qty", store=False)

    @api.depends('product_id', 'qty_done', 'state', 'date')
    def _compute_running_qty(self):
        for record in self:
            record.running_qty = 0.0  # default value

        # Group by product to reduce redundant computation
        products = self.mapped('product_id')
        for product in products:
            moves = self.env['stock.move.line'].search([
                ('product_id', '=', product.id),
                ('state', '=', 'done'),
            ], order='date asc, id asc')

            running_total = 0.0
            for move in moves:
                sign = 1 if move.location_dest_id.usage == 'internal' else -1
                if move.location_id.usage == 'internal' and move.location_dest_id.usage != 'internal':
                    sign = -1  # Outgoing
                elif move.location_id.usage != 'internal' and move.location_dest_id.usage == 'internal':
                    sign = 1  # Incoming
                else:
                    sign = 0  # Internal-to-internal or external-to-external (neutral)

                running_total += sign * move.qty_done
                move.running_qty = running_total


