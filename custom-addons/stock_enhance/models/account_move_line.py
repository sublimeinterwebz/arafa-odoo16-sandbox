from odoo import models, fields, api
from odoo.exceptions import UserError
from ast import literal_eval
from odoo.tools.float_utils import float_round, float_compare, float_is_zero
from odoo.exceptions import ValidationError

class SupplierInvoiceLine(models.Model):
    _inherit = 'account.move.line'

    barcode_lookup = fields.Char(string="Barcode", help="Scan a product barcode to add it to the invoice lines.")

    @api.onchange('barcode_lookup')
    def _onchange_barcode_looku_old(self):
        if self.move_id.move_type == 'out_invoice':

            if self.barcode_lookup:
                # Access picking_type_id from the related account.move model
                picking_location = self.move_id.picking_type_id.default_location_src_id
                if not picking_location:
                    return {
                        'warning': {
                            'title': "Location Not Found",
                            'message': "No source location is defined for this operation.",
                        }
                    }

                # First, try to find the product by barcode
                product = self.env['product.product'].search([('barcode', '=', self.barcode_lookup)], limit=1)

                # If no product found by barcode, try to find by lot/serial number
                lot = None
                if not product:
                    lot = self.env['stock.lot'].search([('name', '=', self.barcode_lookup)], limit=1)
                    if lot:
                        product = lot.product_id

                if product:
                    uom_rounding = product.uom_id.rounding  # Product UoM rounding

                    if product.detailed_type != 'product':
                        self.product_id = product.id
                        self.quantity = 1
                        return

                    # Get available quantity based on whether the product is tracked
                    if product.tracking != 'none' and lot:
                        # For tracked products, check quantity specific to the lot/serial
                        quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                            product, location_id=picking_location, lot_id=lot
                        )
                    else:
                        # For untracked products, check quantity at the product level
                        quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                            product, location_id=picking_location
                        )

                    # Round the quantity using Odoo's float_round
                    quantity_on_hand = float_round(quantity_on_hand, precision_rounding=uom_rounding)

                    # Calculate the total existing quantity for the same barcode_lookup in the current invoice
                    existing_quantity = sum(self.move_id.invoice_line_ids.filtered(lambda line: line.barcode_lookup == self.barcode_lookup and line.product_id).mapped('quantity')) 

                    # Subtract the existing quantity from quantity_on_hand
                    available_quantity = quantity_on_hand - existing_quantity
                #    return {
                #        'warning': {
                #            'title': "Quantities",
                #            'message': f"On hand quantity is {quantity_on_hand:.2f}.\nExisting quantity in invoice is {existing_quantity:.2f}.",
                #        }
                #    }
                    # Check the quantity on hand
                    if product.tracking != 'none' and self.move_id.selling_mode == 'wholesale' and float_compare(available_quantity, 0.0, precision_rounding=uom_rounding) > 0:
                        self.product_id = product.id
                        self.quantity = available_quantity # Set quantity to available quantity
                        return
                    
                    if float_compare(available_quantity, 1.0, precision_rounding=uom_rounding) > 0:
                        self.product_id = product.id
                        self.quantity = 1  # Default quantity
                    #    if lot:
                    #        self.lot_id = lot.id  # Set the lot/serial if applicable
                    elif float_compare(available_quantity, 0.0, precision_rounding=uom_rounding) > 0:
                        self.product_id = product.id
                        self.quantity = available_quantity # Set quantity to available quantity
                    #    if lot:
                    #        self.lot_id = lot.id  # Set the lot/serial if applicable
                    elif float_compare(available_quantity, 0.0, precision_rounding=uom_rounding) <= 0:
                        # If quantity is less than or equal to zero, show a warning and reset fields
                        self.barcode_lookup = False
                        raise UserError("Product is not available in stock. Please make a sales order instead.")
                
                else:
                    # Show a warning if no product or lot/serial is found
                    self.barcode_lookup = False
                    raise UserError("No product found with this barcode or serial number.")
                
#######################################################################################################################################                
        
        elif self.move_id.move_type == 'in_invoice':
            if self.barcode_lookup:
                # First, try to find the product by barcode
                product = self.env['product.product'].search([('barcode', '=', self.barcode_lookup)], limit=1)
                
                if product:
                    self.product_id = product.id
                    self.quantity = 1  # Default quantity, adjust as needed
                    #self.barcode_lookup = False  # Clear the lookup field after use
                else:
                    # Show a warning if no product or lot/serial is found
                    self.barcode_lookup = False
                    return {
                        'warning': {
                            'title': "Product Not Found",
                            'message': "No product found with this barcode or serial number.",
                        }
                    }

    @api.onchange('barcode_lookup')
    def _onchange_barcode_lookup(self):
        if self.move_id.move_type == 'out_invoice':

            if self.barcode_lookup:
                # Access picking_type_id from the related account.move model
                picking_location = self.move_id.picking_type_id.default_location_src_id
                if not picking_location:
                    return {
                        'warning': {
                            'title': "Location Not Found",
                            'message': "No source location is defined for this operation.",
                        }
                    }

                # First, try to find the product by barcode
                product = self.env['product.product'].search([('barcode', '=', self.barcode_lookup)], limit=1)

                # If no product found by barcode, try to find by lot/serial number
                lot = None
                if not product:
                    lot = self.env['stock.lot'].search([('name', '=', self.barcode_lookup)], limit=1)
                    if lot:
                        product = lot.product_id

                if product:
                    uom_rounding = product.uom_id.rounding  # Product UoM rounding

                    if product.detailed_type != 'product':
                        self.product_id = product.id
                        self.quantity = 1
                        return

                    # Get available quantity based on whether the product is tracked
                    if product.tracking != 'none' and lot:
                        # For tracked products, check quantity specific to the lot/serial
                        quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                            product, location_id=picking_location, lot_id=lot
                        )
                    else:
                        # For untracked products, check quantity at the product level
                        quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                            product, location_id=picking_location
                        )

                    # Round the quantity using Odoo's float_round
                    quantity_on_hand = float_round(quantity_on_hand, precision_rounding=uom_rounding)

                    # Calculate the total existing quantity for the same barcode_lookup in the current invoice
                    # Note: We exclude self._origin so that if you are re-scanning an existing line, it doesn't subtract itself
                    existing_quantity = sum(self.move_id.invoice_line_ids.filtered(
                        lambda line: line.barcode_lookup == self.barcode_lookup and line.product_id and line._origin != self._origin
                    ).mapped('quantity')) 

                    # Subtract the existing quantity from quantity_on_hand and apply float_round to prevent 0.7000000000000001
                    available_quantity = float_round(quantity_on_hand - existing_quantity, precision_rounding=uom_rounding)

                    # Check the quantity on hand
                    if product.tracking != 'none' and self.move_id.selling_mode == 'wholesale' and float_compare(available_quantity, 0.0, precision_rounding=uom_rounding) > 0:
                        self.product_id = product.id
                        self.quantity = available_quantity # Set quantity to rounded available quantity
                        return
                    
                    if float_compare(available_quantity, 1.0, precision_rounding=uom_rounding) >= 0:
                        self.product_id = product.id
                        self.quantity = 1.0  # Default quantity
                    elif float_compare(available_quantity, 0.0, precision_rounding=uom_rounding) > 0:
                        self.product_id = product.id
                        self.quantity = available_quantity # Set quantity to rounded available quantity
                    else:
                        # If quantity is less than or equal to zero (using float_compare)
                        self.barcode_lookup = False
                        raise UserError("Product is not available in stock. Please make a sales order instead.")
                
                else:
                    # Show a warning if no product or lot/serial is found
                    self.barcode_lookup = False
                    raise UserError("No product found with this barcode or serial number.")
                
        elif self.move_id.move_type == 'in_invoice':
            if self.barcode_lookup:
                # First, try to find the product by barcode
                product = self.env['product.product'].search([('barcode', '=', self.barcode_lookup)], limit=1)
                
                if product:
                    self.product_id = product.id
                    self.quantity = 1.0  # Default quantity
                else:
                    self.barcode_lookup = False
                    return {
                        'warning': {
                            'title': "Product Not Found",
                            'message': "No product found with this barcode or serial number.",
                        }
                    }
                
    @api.constrains('product_id', 'barcode_lookup', 'move_id')
    def _check_barcode_for_tracked_products(self):
        for line in self:
            move = line.move_id
            product = line.product_id

            # Check if move is a customer invoice and has no invoice_origin
            if move.move_type == 'out_invoice' and not move.invoice_origin:
                if product and product.tracking != 'none':
                    if not line.barcode_lookup:
                        raise ValidationError(
                            f"You must enter a barcode for the tracked product '{product.display_name}' in pre-delivery customer invoices."
                        )

    @api.onchange('product_id', 'barcode_lookup')
    def _onchange_check_barcode_for_tracked_products(self):
        """ Consolidated onchange to handle barcode requirements AND stock availability """
        if not self.move_id or not self.product_id:
            return

        move = self.move_id
        product = self.product_id
        uom_rounding = product.uom_id.rounding

        # Logic applies only to direct Customer Invoices (no origin)
        if move.move_type == 'out_invoice' and not move.invoice_origin:
            
            # --- A. BARCODE CHECK FOR TRACKED PRODUCTS ---
            if product.tracking != 'none' and not self.barcode_lookup:
                return {
                    'warning': {
                        'title': "Missing Barcode",
                        'message': f"You must enter a barcode for the tracked product '{product.display_name}' in pre-delivery customer invoices.",
                    }
                }

            # --- B. STOCK CHECK FOR NON-TRACKED PRODUCTS ---
            # Tracked products are already handled by your other onchange (_onchange_barcode_lookup)
            if product.tracking == 'none' and product.detailed_type == 'product':
                picking_location = move.picking_type_id.default_location_src_id
                
                if not picking_location:
                    return {
                        'warning': {
                            'title': "Configuration Error",
                            'message': "Please define a Source Location in the Operation Type of this invoice to check stock.",
                        }
                    }

                # Use sudo() to avoid the "Access Error" for stock.picking/stock.quant 
                # if the user only has Accounting permissions.
                quantity_on_hand = self.env['stock.quant'].sudo()._get_available_quantity(
                    product, location_id=picking_location
                )
                quantity_on_hand = float_round(quantity_on_hand, precision_rounding=uom_rounding)

                # Calculate quantity already used in OTHER lines of this specific invoice
                # We exclude the current line (self._origin) to prevent self-subtraction
                existing_invoice_qty = sum(move.invoice_line_ids.filtered(
                    lambda l: l.product_id == product and l._origin != self._origin
                ).mapped('quantity'))
                
                available_now = quantity_on_hand - existing_invoice_qty

                # If the product is totally out of stock, block the selection
                if float_compare(available_now, 0.0, precision_rounding=uom_rounding) <= 0:
                    self.product_id = False  # Reset the selection
                    raise UserError(f"Stock Error: '{product.display_name}' is not available in {picking_location.name}. Please create a Sales Order instead.")
                
                # If the current quantity entered exceeds available stock, cap it
                if float_compare(self.quantity, available_now, precision_rounding=uom_rounding) > 0:
                    self.quantity = available_now
                    return {
                        'warning': {
                            'title': "Stock Adjusted",
                            'message': f"Only {available_now} available in {picking_location.name}. Quantity adjusted to maximum available.",
                        }
                    }

################################################################################################################

    def _create_stock_moves(self, picking):
        moves = self.env['stock.move']
        done = self.env['stock.move'].browse()

        # Group lines by product_id
        grouped_lines = {}
        for line in self:
            if line.product_id.id not in grouped_lines:
                grouped_lines[line.product_id.id] = []
            grouped_lines[line.product_id.id].append(line)

        # Iterate over grouped lines and create stock moves
        for product_id, lines in grouped_lines.items():
            # Prepare barcode_lookup array in the desired format
            barcode_quantities = {}
            for line in lines:
                if line.barcode_lookup:
                    if line.barcode_lookup in barcode_quantities:
                        barcode_quantities[line.barcode_lookup] += line.quantity
                    else:
                        barcode_quantities[line.barcode_lookup] = line.quantity

            # Format the barcode_lookup array as ['barcode_1-quantity_1', ...] with float quantities formatted to 2 decimal places
            barcode_lookup_array = [f"{barcode}-{quantity:.2f}" for barcode, quantity in barcode_quantities.items()]

            # Calculate total quantity
            diff_quantity = sum(line.quantity for line in lines)  # Sum quantities for grouped lines

            # Create the stock move template
            template = {
                'name': lines[0].name or '',
                'product_id': product_id,
                'product_uom': lines[0].product_uom_id.id,
                'location_id': picking.picking_type_id.default_location_src_id.id
                if picking.picking_type_id.code == 'outgoing' else
                lines[0].move_id.partner_id.property_stock_supplier.id,
                'location_dest_id': lines[0].move_id.partner_id.property_stock_customer.id
                if picking.picking_type_id.code == 'outgoing' else
                picking.picking_type_id.default_location_dest_id.id,
                'picking_id': picking.id,
                'state': 'draft',
                'company_id': lines[0].move_id.company_id.id,
                'price_unit': lines[0].price_unit,
                'picking_type_id': picking.picking_type_id.id,
                'route_ids': [(6, 0, [x.id for x in self.env['stock.rule'].search([('id', 'in', (2, 3))])])],
                'warehouse_id': picking.picking_type_id.warehouse_id.id,
                'product_uom_qty': diff_quantity,
                'barcode_lookup': str(barcode_lookup_array),  # Store the array as a string
            }

            # Create the stock move
            done += moves.create(template)

        return done
    
    @api.onchange('quantity')
    def _onchange_quantity_check_stock(self):
        if self.move_id.move_type == 'out_invoice':
            """Validate stock availability upon quantity update."""
            for line in self:
                # Proceed only if the line has a valid product and a positive quantity
                if line.product_id and line.quantity > 0:
                    # Ensure the product is storable
                    if line.product_id.detailed_type != 'product':
                        continue  # Skip non-storable products

                    # Calculate total quantity for the same product and barcode_lookup
                    total_quantity = sum(self.move_id.invoice_line_ids.filtered(
                        lambda line_item: line_item.barcode_lookup == line.barcode_lookup and line_item.product_id).mapped('quantity'))

                    # Fetch the default picking location as a record
                    picking_location = self.move_id.picking_type_id.default_location_src_id

                    # Initialize available quantity
                    available_qty = 0  # Default value

                    # Check tracking and fetch available quantities accordingly
                    if line.product_id.tracking != 'none':
                        # For tracked products, fetch the lot based on barcode_lookup
                        lot = self.env['stock.lot'].search([('name', '=', line.barcode_lookup)], limit=1)
                        if lot:
                            # Check quantity specific to the lot/serial
                            available_qty = self.env['stock.quant']._get_available_quantity(
                                line.product_id, location_id=picking_location, lot_id=lot
                            )
                    else:
                        # For untracked products, check quantity at the product level
                        available_qty = self.env['stock.quant']._get_available_quantity(
                            line.product_id, location_id=picking_location
                        )

                    uom_rounding = line.product_id.uom_id.rounding
                    # Raise error if total quantity exceeds available quantity
                    if float_compare(total_quantity, available_qty, precision_rounding=uom_rounding) > 0:
                        raise UserError(
                            f"It's not possible to invoice a product quantity that is not in stock.\n"
                            f"Total Quantity Invoiced: {total_quantity}\n"
                            f"Available Quantity in Stock: {available_qty}"
                        )

