from odoo import models, api
from odoo.exceptions import UserError  # Import UserError at the beginning of your file


class StockMove(models.Model):
    _inherit = 'stock.move'


    def _remove_duplicates(self):
        """Removes duplicate stock move lines based on the 'lot_name' field.
        Only processes incoming transfers (picking_type_id.code == 'incoming').
        Skips products that are not tracked (tracking='none')."""
        
        for move in self:
            # Only process stock moves that are incoming transfers
            if move.picking_type_id.code == 'incoming':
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

    def confirm_and_remove_duplicates(self):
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

"""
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
"""