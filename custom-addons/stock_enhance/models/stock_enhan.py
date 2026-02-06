from odoo import models, fields, api, _
from odoo.exceptions import UserError  # Import UserError at the beginning of your file
import logging
_logger = logging.getLogger(__name__)

class StockMove(models.Model):
    _inherit = 'stock.move'


    def _remove_duplicates_old(self):
        """Removes duplicate stock move lines based on the 'lot_name' field.
        Only processes incoming transfers (picking_type_id.code == 'incoming').
        Skips products that are not tracked (tracking='none')."""
        
        for move in self:
            # Only process stock moves that are incoming transfers
            if move.picking_type_id.code == 'incoming':
                move_lines = move.move_line_ids.filtered(lambda ml: ml.product_id.tracking != 'none')
                seen = set()
                
                # FIXED: Initialize duplicates as an empty recordset here
                duplicates = self.env['stock.move.line']
                empty_lot_lines = self.env['stock.move.line']

                for line in move_lines:
                    if not line.lot_name:
                        # Collect lines with empty lot_name for tracked products
                        empty_lot_lines |= line
                    elif line.lot_name in seen:
                        # FIXED: Now 'line' exists, so we can check for database duplicates correctly
                        # though the 'seen' set logic below already handles local duplicates.
                        duplicates |= line
                    else:
                        seen.add(line.lot_name)

                # Unlink only duplicates and empty lot_name lines for tracked products
                (duplicates + empty_lot_lines).unlink()

    def _cleanup_empty_lines(self):
        """Stage 1: Only remove empty lines if they are TRULY redundant."""
        for move in self:
            # We only delete a line if it has no lot AND no quantity 
            # AND there is at least one other line already filled.
            all_lines = move.move_line_ids
            filled_lines = all_lines.filtered(lambda l: l.lot_name or l.qty_done > 0)
            
            if filled_lines:
                empty_redundant_lines = all_lines.filtered(lambda l: not l.lot_name and l.qty_done <= 0)
                if empty_redundant_lines:
                    _logger.info("Stage 1: Removing %s redundant empty placeholders.", len(empty_redundant_lines))
                    empty_redundant_lines.sudo().unlink()

    def _remove_duplicate_lots(self):
        """Stage 2: Remove duplicates based on lot_name text."""
        total_removed =0
        for move in self:
            seen_lots = set()
            to_unlink = self.env['stock.move.line']
            
            # Sort by qty_done descending so we keep the line that actually has the stock
            tracked_lines = move.move_line_ids.filtered(lambda l: l.lot_name).sorted(key=lambda r: r.qty_done, reverse=True)
            

            for line in tracked_lines:
                if line.lot_name in seen_lots:
                    _logger.warning("Stage 2: Removing duplicate lot line %s for '%s'", line.id, line.lot_name)
                    to_unlink |= line
                    total_removed += len(to_unlink)
                else:
                    seen_lots.add(line.lot_name)
            
            if to_unlink:
                to_unlink.sudo().unlink()

        return total_removed # <--- Returns integer for the notification
    
    def _remove_null_lot_lines(self):
        """
        Standalone method to remove lines that have no lot/serial assigned.
        Target: Lines where lot_name is empty AND lot_id is not set.
        """
        for move in self:
            # 1. Identify lines with no lot information
            null_lot_lines = move.move_line_ids.filtered(
                lambda l: not l.lot_name and not l.lot_id
            )            
            null_lot_lines.sudo().unlink()

    def confirm_and_remove_duplicates(self):
        self.ensure_one()
        # Step 1: Clean ghost lines
        self._cleanup_empty_lines()
        
        # Step 2: Clear cache to see actual state
        self.env.cache.invalidate() 
        
        # Step 3: Remove true duplicates

        self._remove_duplicate_lots()

        self._remove_null_lot_lines()  # Optional: Clean up any remaining null lot lines after duplicates are removed        
        
        # Step 4: Final Odoo Confirmation
        return self._action_confirm()

    def confirm_and_remove_duplicates_old(self):
            """Remove duplicates and confirm the stock move."""
            for move in self:
                # Call the _remove_duplicates method
                move._remove_duplicates()

            # Call the default confirmation method
            return self._action_confirm()


    def action_assign_serial_show_details(self):
    #Populate `next_serial` with the next serial number from the sequence `stock.lot.serial`, 
    #and assign `lot_name` accordingly before returning `action_show_details`.
        self.ensure_one()
        # Always populate `next_serial` with the next value from the sequence
        try:
            # Get the next serial number from the sequence
            next_serial = self.env['ir.sequence'].next_by_code('stock.lot.serial')
            if not next_serial:
                raise UserError(_("The Serial Numbers sequence is not configured or returned no value."))
            self.next_serial = next_serial  # Set `next_serial` field
        except Exception as e:
            raise UserError(_(
                "Unable to retrieve the next serial number from the Serial Numbers sequence. "
                "Please ensure the sequence exists and is correctly configured.\n\nDetails: %s"
            ) % str(e))

        # Generate serial numbers and proceed with the action
        self._generate_serial_numbers()

        if self.next_serial_count:
            self.update_sequence_next_number(self.next_serial_count)
        else:
            raise UserError(_("The field Number of SN is not set. Please provide a valid value."))
        
        return self.action_show_details()

    def update_sequence_next_number(self, next_serial_count):
        """
        Update the number_next_actual of the stock.lot.serial sequence by adding next_serial_count.
        :param next_serial_count: The value to add to number_next_actual.
        """
        # Find the sequence with the code 'stock.lot.serial'
        sequence = self.env['ir.sequence'].search([('code', '=', 'stock.lot.serial')], limit=1)
        
        if not sequence:
            raise UserError(_("The Serial Numbers sequence is not found. Please ensure it is configured correctly."))

        # Update the number_next_actual
        new_next_actual = sequence.number_next_actual + next_serial_count - sequence.number_increment
        sequence.sudo().write({'number_next_actual': new_next_actual})

        return True




    

  