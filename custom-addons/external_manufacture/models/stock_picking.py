from odoo import models, fields, api, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    from_emo = fields.Boolean(string='MO',default=False)
    emo_done = fields.Boolean(string='MO Done',default=False)
    is_receipt = fields.Boolean(string="Is Receipt", compute='_compute_is_receipt', store=True)

    @api.depends('picking_type_id.code')
    def _compute_is_receipt(self):
        for rec in self:
            rec.is_receipt = rec.picking_type_id.code == 'incoming'

    def _action_done(self):
        for picking in self:
            # Skip if not related to EMO
            if not picking.from_emo:
                continue

            # Get the linked Manufacture Order
            mo = self.env['manufacture.order'].search([
                ('order_name', '=', picking.origin)
            ], limit=1)

            if picking.picking_type_id.code == 'outgoing':
                # Delivery: Update delivered_qty in lines.out
                product_done_qty = {}
                for move in picking.move_ids:
                    total_done = sum(move.move_line_ids.mapped('qty_done'))
                    product_id = move.product_id.id
                    product_done_qty[product_id] = product_done_qty.get(product_id, 0.0) + total_done

                for product_id, total_qty in product_done_qty.items():
                    lines_out = self.env['manufacture.order.lines.out'].search([
                        ('move_id', '=', picking.id),
                        ('product_id', '=', product_id)
                    ])
                    for line in lines_out:
                        line.delivered_qty = total_qty

        return super()._action_done()
    
    def update_emo_receipt_from_picking(self):
        for picking in self:
            if not picking.from_emo or picking.picking_type_id.code != 'incoming':
                continue  # Only apply to EMO-originated receipts

            # Get the linked MO by origin name
            mo = self.env['manufacture.order'].search([
                ('order_name', '=', picking.origin)
            ], limit=1)

            if not mo:
                raise UserError(_("No related Manufacture Order found for origin '%s'.") % picking.origin)

            # Aggregate done qty per product
            product_done_qty = {}
            for move in picking.move_ids:
                qty_done = sum(move.move_line_ids.mapped('qty_done'))
                product_id = move.product_id.id
                product_done_qty[product_id] = product_done_qty.get(product_id, 0.0) + qty_done

            # Update lines_in with received quantities
            for product_id, total_qty in product_done_qty.items():
                lines_in = mo.lines_in_ids.filtered(
                    lambda l: l.product_id.id == product_id and l.picking_id.id == picking.id
                )
                for line in lines_in:
                    line.received_qty = total_qty

            # ✅ Step 2.5: Update proportional service lines with total received incoming quantity
            total_received_qty = sum(mo.lines_in_ids.filtered(lambda l: l.expected_qty > 0).mapped('received_qty'))

            for line in mo.service_lines_ids.filtered(lambda l: l.proportional_service):
                line.quantity = total_received_qty

            # Update MO state and mark picking as done for EMO
            mo.state = 'receipt'
            picking.emo_done = True
