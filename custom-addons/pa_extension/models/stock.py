from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from odoo.osv import expression
from odoo.exceptions import UserError
from odoo.tools import OrderedSet


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    roll = fields.Boolean(
        string='Roll',
        compute='_compute_roll',
        store=True,
        help="Indicates whether the 'roll' attribute is set for the product variant."
    )

    @api.depends('product_id')
    def _compute_roll(self):
        for line in self:
            roll_value = False
            if line.product_id:
                # Fetch the attribute values of the product variant
                attribute_values = line.product_id.product_template_attribute_value_ids
                if attribute_values:
                    # Check if any of the attribute values correspond to the 'roll' field
                    roll_value = any(attr_value.product_attribute_value_id.roll for attr_value in attribute_values if attr_value.product_attribute_value_id)
                # If no attribute values, roll remains False
            # If no product_id, roll remains False
            line.roll = roll_value


    @api.onchange('qty_done', 'product_uom_id')
    def _onchange_qty_done(self):
#        When the user is encoding a move line for a tracked product, we apply some logic to
#        help him. This onchange will warn him if he set `qty_done` to a non-supported value.
        
        res = {}
        if self.qty_done and self.product_id.tracking == 'serial':
            # Allow quantities other than 1.0 if roll is True
            if not self.roll:
                qty_done = self.product_uom_id._compute_quantity(self.qty_done, self.product_id.uom_id)
                if float_compare(qty_done, 1.0, precision_rounding=self.product_id.uom_id.rounding) != 0:
                    message = _('You can only process 1.0 %s of products with unique serial number.', self.product_id.uom_id.name)
                    res['warning'] = {'title': _('Warning'), 'message': message}
        return res

   
    from odoo import models, fields, api

class StockQuant(models.Model):
    _inherit = 'stock.quant'

    roll_value = fields.Boolean(
        string='Roll',
        compute='_compute_roll_value',
        store=True
    )

    @api.depends('product_id')
    def _compute_roll_value(self):
        for line in self:
            if line.product_id:
                # Fetch the attribute values of the product variant
                attribute_values = line.product_id.product_template_attribute_value_ids
                # Check if any of the attribute values correspond to the 'roll' field
                line.roll_value = any(
                    attr_value.product_attribute_value_id.roll 
                    for attr_value in attribute_values 
                    if attr_value.product_attribute_value_id
                )
            else:
                # Explicitly set roll_value to False if no product_id
                line.roll_value = False


    
    @api.constrains('quantity')
    def check_quantity(self):
        # Filter serial-tracked quants that are not inventory usage and have a lot
        sn_quants = self.filtered(
            lambda q: q.product_id.tracking == 'serial' and q.location_id.usage != 'inventory' and q.lot_id
        )
        if not sn_quants:
            return
        
        # Build domain for group checking
        domain = expression.OR([
            [('product_id', '=', q.product_id.id), ('location_id', '=', q.location_id.id), ('lot_id', '=', q.lot_id.id)]
            for q in sn_quants
        ])
        groups = self.read_group(
            domain,
            ['quantity'],
            ['product_id', 'location_id', 'lot_id'],
            orderby='id',
            lazy=False,
        )
        
        # Iterate through grouped results to validate quantities
        for group in groups:
            product = self.env['product.product'].browse(group['product_id'][0])
            lot = self.env['stock.lot'].browse(group['lot_id'][0])
            uom = product.uom_id

            # Skip validation for products with `roll=True` in quants
            quant_with_roll = self.filtered(
                lambda q: q.product_id.id == product.id and q.lot_id.id == lot.id and q.roll_value
            )
            if quant_with_roll:
                continue
            
            # Validate the quantity for other products
            if float_compare(abs(group['quantity']), 1, precision_rounding=uom.rounding) > 0:
                raise ValidationError(
                    _('Serial number has already been assigned: \n Product: %s, Serial Number: %s') 
                    % (product.display_name, lot.name)
                )
   
class StockMove(models.Model):
    _inherit = 'stock.move'
    roll = fields.Boolean(
        string='Roll',
        compute='_compute_roll_val',
        store=True
    )

    @api.depends('product_id')
    def _compute_roll_val(self):
        for line in self:
            roll_value = False
            if line.product_id:
                # Fetch the attribute values of the product variant
                attribute_values = line.product_id.product_template_attribute_value_ids
                if attribute_values:
                    # Check if any of the attribute values correspond to the 'roll' field
                    roll_value = any(attr_value.product_attribute_value_id.roll for attr_value in attribute_values if attr_value.product_attribute_value_id)
                # If no attribute values, roll remains False
            # If no product_id, roll remains False
            line.roll = roll_value

    def _update_reserved_quantity(self, need, available_quantity, location_id, lot_id=None, package_id=None, owner_id=None, strict=True):
        
        self.ensure_one()

        if not lot_id:
            lot_id = self.env['stock.lot']
        if not package_id:
            package_id = self.env['stock.quant.package']
        if not owner_id:
            owner_id = self.env['res.partner']

        # Do full packaging reservation when it's needed
        if self.product_packaging_id and self.product_id.product_tmpl_id.categ_id.packaging_reserve_method == "full":
            available_quantity = self.product_packaging_id._check_qty(available_quantity, self.product_id.uom_id, "DOWN")

        taken_quantity = min(available_quantity, need)

        # Adjust for UoM compatibility
        if not strict and self.product_id.uom_id != self.product_uom:
            taken_quantity_move_uom = self.product_id.uom_id._compute_quantity(taken_quantity, self.product_uom, rounding_method='DOWN')
            taken_quantity = self.product_uom._compute_quantity(taken_quantity_move_uom, self.product_id.uom_id, rounding_method='HALF-UP')

        quants = []
        rounding = self.env['decimal.precision'].precision_get('Product Unit of Measure')

        # Handle serial tracking with `roll` condition
        if self.product_id.tracking == 'serial' and not self.roll:
            if float_compare(taken_quantity, int(taken_quantity), precision_digits=rounding) != 0:
                taken_quantity = 0

        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                if not float_is_zero(taken_quantity, precision_rounding=self.product_id.uom_id.rounding):
                    quants = self.env['stock.quant']._update_reserved_quantity(
                        self.product_id, location_id, taken_quantity, lot_id=lot_id,
                        package_id=package_id, owner_id=owner_id, strict=strict
                    )
        except UserError:
            taken_quantity = 0

        # Find a candidate move line to update or create a new one.
        serial_move_line_vals = []
        for reserved_quant, quantity in quants:
            to_update = next((line for line in self.move_line_ids if line._reservation_is_updatable(quantity, reserved_quant)), False)
            if to_update:
                uom_quantity = self.product_id.uom_id._compute_quantity(quantity, to_update.product_uom_id, rounding_method='HALF-UP')
                uom_quantity = float_round(uom_quantity, precision_digits=rounding)
                uom_quantity_back_to_product_uom = to_update.product_uom_id._compute_quantity(uom_quantity, self.product_id.uom_id, rounding_method='HALF-UP')
            if to_update and float_compare(quantity, uom_quantity_back_to_product_uom, precision_digits=rounding) == 0:
                to_update.with_context(bypass_reservation_update=True).reserved_uom_qty += uom_quantity
            else:
                if self.product_id.tracking == 'serial' and not self.roll:
                    # Move lines with serial-tracked product_id cannot be to-update candidates. Delay the creation to speed up candidates search + create.
                    serial_move_line_vals.extend([self._prepare_move_line_vals(quantity=1, reserved_quant=reserved_quant) for i in range(int(quantity))])
                else:
                    # Treat roll=True serial-tracked products as lot-tracked
                    self.env['stock.move.line'].create(self._prepare_move_line_vals(quantity=quantity, reserved_quant=reserved_quant))
        self.env['stock.move.line'].create(serial_move_line_vals)
        return taken_quantity

 
    def _action_assign(self, force_qty=False):
        """ Reserve stock moves by creating their stock move lines. A stock move is
        considered reserved once the sum of `reserved_qty` for all its move lines is
        equal to its `product_qty`. If it is less, the stock move is considered
        partially available.
        """
        StockMove = self.env['stock.move']
        assigned_moves_ids = OrderedSet()
        partially_available_moves_ids = OrderedSet()
        reserved_availability = {move: move.reserved_availability for move in self}
        roundings = {move: move.product_id.uom_id.rounding for move in self}
        move_line_vals_list = []
        moves_to_redirect = OrderedSet()
        moves_to_assign = self

        if not force_qty:
            moves_to_assign = self.filtered(lambda m: m.state in ['confirmed', 'waiting', 'partially_available'])

        moves_mto = moves_to_assign.filtered(lambda m: m.move_orig_ids and not m._should_bypass_reservation())
        quants_cache = self.env['stock.quant']._get_quants_by_products_locations(moves_mto.product_id, moves_mto.location_id)

        for move in moves_to_assign:
            rounding = roundings[move]
            missing_reserved_uom_quantity = (move.product_uom_qty if not force_qty else force_qty) - reserved_availability[move]
            missing_reserved_quantity = move.product_uom._compute_quantity(missing_reserved_uom_quantity, move.product_id.uom_id, rounding_method='HALF-UP')

            if move._should_bypass_reservation():
                # Directly create move line(s) without impacting quants
                if move.move_orig_ids:
                    available_move_lines = move._get_available_move_lines(assigned_moves_ids, partially_available_moves_ids)
                    for (location_id, lot_id, package_id, owner_id), quantity in available_move_lines.items():
                        qty_added = min(missing_reserved_quantity, quantity)
                        move_line_vals = move._prepare_move_line_vals(qty_added)
                        move_line_vals.update({
                            'location_id': location_id.id,
                            'lot_id': lot_id.id,
                            'lot_name': lot_id.name,
                            'owner_id': owner_id.id,
                            'package_id': package_id.id,
                        })
                        move_line_vals_list.append(move_line_vals)
                        missing_reserved_quantity -= qty_added
                        if float_is_zero(missing_reserved_quantity, precision_rounding=move.product_id.uom_id.rounding):
                            break

                if missing_reserved_quantity and move.product_id.tracking == 'serial' and (move.picking_type_id.use_create_lots or move.picking_type_id.use_existing_lots):
                    for i in range(int(missing_reserved_quantity)):
                        move_line_vals_list.append(move._prepare_move_line_vals(quantity=1))
                elif missing_reserved_quantity:
                    to_update = move.move_line_ids.filtered(lambda ml: ml.product_uom_id == move.product_uom and
                                                            ml.location_id == move.location_id and
                                                            ml.location_dest_id == move.location_dest_id and
                                                            ml.picking_id == move.picking_id and
                                                            not ml.lot_id and
                                                            not ml.package_id and
                                                            not ml.owner_id)
                    if to_update:
                        to_update[0].reserved_uom_qty += move.product_id.uom_id._compute_quantity(
                            missing_reserved_quantity, move.product_uom, rounding_method='HALF-UP')
                    else:
                        move_line_vals_list.append(move._prepare_move_line_vals(quantity=missing_reserved_quantity))
                    assigned_moves_ids.add(move.id)
                    moves_to_redirect.add(move.id)
            else:

                # Adjust for delivery operations only

                if move.picking_id.picking_type_code == 'outgoing':
                    # Check for matching barcode_lookup in account.move.line
                    move_lines = self.env['account.move.line'].search([('move_id', '=', move.picking_id.id)])
                    barcode_lookup_values = move_lines.mapped('barcode_lookup')
                    
                    if barcode_lookup_values:
                        matching_lots = self.env['stock.quant'].search([
                            ('product_id', '=', move.product_id.id),
                            ('lot_id.name', 'in', barcode_lookup_values),
                            ('location_id', '=', move.location_id.id),
                        ])
                        if matching_lots:
                            for lot in matching_lots:
                                qty_needed = min(lot.quantity, missing_reserved_quantity)
                                
                                # Prepare move line values
                                move_line_vals = move._prepare_move_line_vals(quantity=qty_needed)
                                # Assign the lot_id afterwards
                                move_line_vals['lot_id'] = lot.lot_id.id  # Assuming lot_id is accessible here
                                
                                move_line_vals_list.append(move_line_vals)
                                
                                missing_reserved_quantity -= qty_needed
                                if float_is_zero(missing_reserved_quantity, precision_rounding=rounding):
                                    break


                # Proceed with original assignment logic if no matches found
                if float_is_zero(move.product_uom_qty, precision_rounding=move.product_uom.rounding):
                    assigned_moves_ids.add(move.id)
                elif not move.move_orig_ids:
                    if move.procure_method == 'make_to_order':
                        continue
                    need = missing_reserved_quantity
                    if float_is_zero(need, precision_rounding=rounding):
                        assigned_moves_ids.add(move.id)
                        continue

                    forced_package_id = move.package_level_id.package_id or None
                    available_quantity = move._get_available_quantity(move.location_id, package_id=forced_package_id)
                    if available_quantity <= 0:
                        continue
                    taken_quantity = move._update_reserved_quantity(need, available_quantity, move.location_id, package_id=forced_package_id, strict=False)
                    if float_is_zero(taken_quantity, precision_rounding=rounding):
                        continue
                    moves_to_redirect.add(move.id)
                    if float_compare(need, taken_quantity, precision_rounding=rounding) == 0:
                        assigned_moves_ids.add(move.id)
                    else:
                        partially_available_moves_ids.add(move.id)
                else:
                    # Check what our parents brought and what our siblings took to distribute.
                    available_move_lines = move._get_available_move_lines(assigned_moves_ids, partially_available_moves_ids)
                    if not available_move_lines:
                        continue
                    for move_line in move.move_line_ids.filtered(lambda m: m.reserved_qty):
                        if available_move_lines.get((move_line.location_id, move_line.lot_id, move_line.package_id, move_line.owner_id)):
                            available_move_lines[(move_line.location_id, move_line.lot_id, move_line.package_id, move_line.owner_id)] -= move_line.reserved_qty
                    for (location_id, lot_id, package_id, owner_id), quantity in available_move_lines.items():
                        need = move.product_qty - sum(move.move_line_ids.mapped('reserved_qty'))
                        available_quantity = move._get_available_quantity(location_id, lot_id=lot_id, package_id=package_id, owner_id=owner_id, strict=True)
                        if float_is_zero(available_quantity, precision_rounding=rounding):
                            continue
                        taken_quantity = move.with_context(quants_cache=quants_cache)._update_reserved_quantity(need, min(quantity, available_quantity), location_id, lot_id, package_id, owner_id)
                        if float_is_zero(taken_quantity, precision_rounding=rounding):
                            continue
                        moves_to_redirect.add(move.id)
                        if float_is_zero(need - taken_quantity, precision_rounding=rounding):
                            assigned_moves_ids.add(move.id)
                            break
                        partially_available_moves_ids.add(move.id)
            if move.product_id.tracking == 'serial':
                move.next_serial_count = move.product_uom_qty

        self.env['stock.move.line'].create(move_line_vals_list)
        StockMove.browse(partially_available_moves_ids).write({'state': 'partially_available'})
        StockMove.browse(assigned_moves_ids).write({'state': 'assigned'})
        if not self.env.context.get('bypass_entire_pack'):
            self.picking_id._check_entire_pack()
        StockMove.browse(moves_to_redirect).move_line_ids._apply_putaway_strategy()
