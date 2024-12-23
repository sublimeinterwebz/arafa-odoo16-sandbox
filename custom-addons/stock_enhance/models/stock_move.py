from odoo.tools.misc import OrderedSet
from odoo import models, fields, api
from odoo.tools.float_utils import float_compare, float_is_zero
import logging
from ast import literal_eval  # Import literal_eval for barcode parsing
from odoo.tools.safe_eval import safe_eval

class StockMove(models.Model):
    _inherit = 'stock.move'

    barcode_lookup = fields.Char(string="Barcode Lookup", help="The barcode or serial number from the invoice line.")

    def _action_confirm_en(self, merge=True, merge_into=False):
        # Call the existing logic for stock move confirmation
        moves = super(StockMove, self)._action_confirm(merge=merge, merge_into=merge_into)

        # Process only moves that are part of tracked products
        tracked_moves = moves.filtered(lambda m: m.product_id.tracking != 'none')

        for move in tracked_moves:
            if not move.barcode_lookup:
                continue

            # Parse the barcode_lookup field safely using literal_eval
            try:
                barcode_list = literal_eval(move.barcode_lookup)
                if not isinstance(barcode_list, list):
                    continue
            except (ValueError, SyntaxError):
                continue

            # Clean and process barcodes from the parsed list
            barcodes = [barcode.strip() for barcode in barcode_list if isinstance(barcode, str) and barcode.strip()]

            # Fetch or create lots for the barcodes
            lots = {}
            for barcode in barcodes:
                lot = self.env['stock.lot'].search([
                    ('name', '=', barcode),
                    ('product_id', '=', move.product_id.id)
                ], limit=1)

                if not lot:
                    lot = self.env['stock.lot'].create({
                        'name': barcode,
                        'product_id': move.product_id.id,
                        'company_id': move.company_id.id,
                    })
                lots[barcode] = lot

            # Update existing move lines with barcodes
            move_lines = move.move_line_ids.sorted(key=lambda ml: ml.id)
            for idx, barcode in enumerate(barcodes):
                if idx < len(move_lines):
                    move_line = move_lines[idx]
                    lot = lots[barcode]
                    # Update the move line with the corresponding lot/serial
                    move_line.update({
                        'lot_id': lot.id,
                        'lot_name': lot.name,
                    })
                #else:
                    # Log a warning if there are more barcodes than move lines
                    #_logger.warning(f"Not enough move lines to assign barcode {barcode} for move {move.id}")

        # Return confirmed moves
        return moves
    
class StockLot(models.Model):
    _inherit = 'stock.lot'

    quantity = fields.Float(
        string="On Hand Quantity",
        compute="_compute_quantity",
        store=True,
        help="The total quantity on hand for this lot across all locations.",
    )

    @api.depends('quant_ids.quantity')
    def _compute_quantity(self):
        for lot in self:
            lot.quantity = sum(lot.quant_ids.filtered(lambda q: q.location_id.usage == 'internal').mapped('quantity'))

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    lot_id = fields.Many2one(
    'stock.lot', 'Barcode',
    domain="[('product_id', '=', product_id), ('company_id', '=', company_id), ('quantity', '>', 0)]",
    check_company=True
    )

"""

    def _action_confirm_en(self, merge=True, merge_into=False):
        # Call the existing logic for stock move confirmation
        moves = super(StockMove, self)._action_confirm(merge=merge, merge_into=merge_into)
        
        # Process only moves that are part of tracked products
        tracked_moves = moves.filtered(lambda m: m.product_id.tracking != 'none')
        
        for move in tracked_moves:
            if not move.barcode_lookup:
                continue

            # Parse the barcode_lookup field safely using literal_eval
            try:
                barcode_list = literal_eval(move.barcode_lookup)
                if not isinstance(barcode_list, list):
                    continue
            except (ValueError, SyntaxError):
                continue

            # Clean and process barcodes from the parsed list
            barcodes = [barcode.strip() for barcode in barcode_list if isinstance(barcode, str) and barcode.strip()]
            
            # Remove the original move lines created by the parent method
            move.move_line_ids.unlink()

            # Create new move lines for the barcodes
            for barcode in barcodes:
                lot = self.env['stock.lot'].search([
                    ('name', '=', barcode),
                    ('product_id', '=', move.product_id.id)
                ], limit=1)

                # Create the lot if it doesn't exist
                if not lot:
                    lot = self.env['stock.lot'].create({
                        'name': barcode,
                        'product_id': move.product_id.id,
                        'company_id': move.company_id.id,
                    })

                # Create a new move line
                move_line_vals = move._prepare_move_line_vals()
                move_line_vals.update({
                    'lot_id': lot.id,
                    'qty_done': move.product_uom_qty / len(barcodes),  # Split reserved quantity equally
                #    'reserved_uom_qty': 0.0,  # Set qty_done to zero
                })
                self.env['stock.move.line'].create(move_line_vals)
                
        # Return confirmed moves
        return moves


""" 