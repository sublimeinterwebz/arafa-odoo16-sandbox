from odoo import models, api

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _create_invoices(self, grouped=False, final=False, date=None):
        # Call super to get the invoices normally
        moves = super()._create_invoices(grouped=grouped, final=final, date=date)

        for order in self:
            for move in moves.filtered(lambda m: m.invoice_origin == order.name):
                # Find the first picking linked to this sale order
                picking = order.picking_ids.filtered(
                    lambda p: p.state in ['done', 'assigned', 'confirmed']
                )[:1]

                # Only set picking_count if there's any line to invoice
                if any(line.qty_delivered > 0 for line in order.order_line):
                    move.picking_count = 1
                    if picking:
                        move.invoice_picking_id = picking.id

        return moves
