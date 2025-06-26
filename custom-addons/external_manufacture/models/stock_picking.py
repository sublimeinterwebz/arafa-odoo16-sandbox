from odoo import models

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()

        for picking in self:
            if picking.picking_type_id.code == 'outgoing' and picking.origin and picking.origin.startswith('MO-'):
                # Aggregate quantity_done from move lines per product
                product_done_qty = {}
                for move in picking.move_ids:
                    total_done = sum(move.move_line_ids.mapped('qty_done'))
                    if move.product_id.id in product_done_qty:
                        product_done_qty[move.product_id.id] += total_done
                    else:
                        product_done_qty[move.product_id.id] = total_done

                # Update corresponding manufacture.order.lines.out
                for product_id, total_qty in product_done_qty.items():
                    lines_out = self.env['manufacture.order.lines.out'].search([
                        ('move_id', '=', picking.id),
                        ('product_id', '=', product_id)
                    ])
                    for line in lines_out:
                        line.delivered_qty = total_qty

        return res
