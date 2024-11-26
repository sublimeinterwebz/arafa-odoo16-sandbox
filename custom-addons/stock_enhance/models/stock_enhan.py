from odoo import models, api

class StockMove(models.Model):
    _inherit = 'stock.move'

    @api.model
    def create(self, vals):
        record = super(StockMove, self).create(vals)
        # Ensure only relevant move lines are cleaned up
        record._remove_duplicates()
        return record

    def write(self, vals):
        # Call the original write method to update the record
        result = super(StockMove, self).write(vals)
        # Remove duplicates after updating the record
        self._remove_duplicates()
        return result

    def _remove_duplicates(self):
        
    #    Removes duplicate stock move lines based on the 'lot_name' field.
    #    Skips products that are not tracked (tracking='none').
        
        for move in self:
            # Only process stock moves with tracked products
            move_lines = move.move_line_ids.filtered(lambda ml: ml.product_id.tracking != 'none')
            seen = set()
            duplicates = self.env['stock.move.line']
            empty_lot_lines = self.env['stock.move.line']

            for line in move_lines:
                if not line.lot_name:
                    # Collect lines with empty lot_name for tracked products
                    empty_lot_lines |= line
                elif line.lot_name in seen:
                    # Collect duplicate lines based on lot_name
                    duplicates |= line
                else:
                    seen.add(line.lot_name)

            # Unlink only duplicates and empty lot_name lines for tracked products
            (duplicates + empty_lot_lines).unlink()
"""
class StockMove(models.Model):
    _inherit = 'stock.move'

    @api.model
    def create(self, vals):
        # Check context to remove duplicates
        if self.env.context.get('confirm_remove_duplicates'):
            vals = self._remove_duplicates(vals)  # Pass vals to the function if necessary
        return super(StockMove, self).create(vals)

    def write(self, vals):
        # Check context to remove duplicates
        if self.env.context.get('confirm_remove_duplicates'):
            self._remove_duplicates()  # Call the method directly without vals
        return super(StockMove, self).write(vals)

    def _remove_duplicates(self):
        # Removes duplicate stock move lines based on the 'lot_name' field.
        # Skips products that are not tracked (tracking='none').
        
        for move in self:
            move_lines = move.move_line_ids
            seen = set()
            duplicates = self.env['stock.move.line']
            empty_lot_lines = self.env['stock.move.line']
            
            for line in move_lines:
                # Check the tracking type of the product
                product_tracking = line.product_id.tracking
                if product_tracking == 'none':
                    # Skip non-tracked products
                    continue
                
                if not line.lot_name:
                    # Collect lines with empty lot_name for tracked products
                    empty_lot_lines |= line
                elif line.lot_name in seen:
                    # Collect duplicate lines based on lot_name
                    duplicates |= line
                else:
                    seen.add(line.lot_name)
            
            # Unlink only duplicates and empty lot_name lines for tracked products
            (duplicates + empty_lot_lines).unlink()
"""