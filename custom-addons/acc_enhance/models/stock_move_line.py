from odoo import models, fields, api
from odoo.exceptions import UserError

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    lot_name_input = fields.Char(
        string="Lot/Serial Input",
        related="lot_id.name",
        readonly=False,
        help="Enter a lot or serial number manually"
    )


    running_qty = fields.Float(string="Balance", compute="_compute_running_qty", store=False)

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

    @api.onchange('lot_name_input')
    def _onchange_lot_name_input(self):
        if not self.lot_name_input or not self.product_id or not self.location_id:
            return

        Lot = self.env['stock.lot']
        lot = Lot.search([
            ('name', '=', self.lot_name_input),
            ('product_id', '=', self.product_id.id),
            ('company_id', '=', self.company_id.id)
        ], limit=1)

        picking_code = (
            getattr(self, 'picking_code', False) or 
            getattr(self.picking_type_id, 'code', False) or 
            getattr(self.picking_id.picking_type_id, 'code', False)
        )

        if lot and picking_code != 'incoming':
            # Filter quants for this product and location
            quants = lot.quant_ids.filtered(
                lambda q: q.product_id == self.product_id and q.location_id == self.location_id
            )
            total_qty = sum(quants.mapped('quantity'))

            if total_qty <= 0:
                self.lot_name_input = False
                raise UserError("The lot exists but has no available quantity in this location.")
            
            # Assign lot_id and quantities
            self.lot_id = lot.id
            self.qty_done = total_qty
            self.reserved_uom_qty = total_qty
            

        elif picking_code == 'incoming' and not lot:
            # Create the new lot if it doesn't exist
            new_lot = Lot.create({
                'name': self.lot_name_input,
                'product_id': self.product_id.id,
                'company_id': self.company_id.id,
            })
            
            self.lot_id = new_lot.id
            # Set default quantities for new lots if applicable
            if self.qty_done == 0 or not self.qty_done:            
                self.qty_done = 1.0  # Or whatever your default initial quantity should be

        elif not lot and picking_code != 'incoming':
            self.lot_name_input = False
            raise UserError("Invalid Lot/Serial Number!")