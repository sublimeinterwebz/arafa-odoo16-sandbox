from odoo import models, fields, api
from odoo.exceptions import UserError
from ast import literal_eval


class SupplierInvoiceLine(models.Model):
    _inherit = 'account.move.line'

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


class InvoiceStockMove(models.Model):
    _inherit = 'account.move'

    def action_stock_move(self):
        if not self.picking_type_id:
            raise UserError(_(
                " Please select a picking type"))
        for order in self:
            if not self.invoice_picking_id:
                pick = {}
                if self.picking_type_id.code == 'outgoing':
                    pick = {
                        'picking_type_id': self.picking_type_id.id,
                        'partner_id': self.partner_id.id,
                        'origin': self.name,
                        'location_dest_id': self.partner_id.property_stock_customer.id,
                        'location_id': self.picking_type_id.default_location_src_id.id,
                        'move_type': 'direct'
                    }
                if self.picking_type_id.code == 'incoming':
                    pick = {
                        'picking_type_id': self.picking_type_id.id,
                        'partner_id': self.partner_id.id,
                        'origin': self.name,
                        'location_dest_id': self.picking_type_id.default_location_dest_id.id,
                        'location_id': self.partner_id.property_stock_supplier.id,
                        'move_type': 'direct'
                    }
                picking = self.env['stock.picking'].create(pick)
                self.invoice_picking_id = picking.id
                self.picking_count = len(picking)
                moves = order.invoice_line_ids.filtered(
                    lambda r: r.product_id.type in ['product', 'consu'])._create_stock_moves(picking)
                move_ids = moves._action_confirm_en()
                move_ids._action_assign()
                
