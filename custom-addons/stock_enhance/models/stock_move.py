from odoo.tools.misc import clean_context, OrderedSet
from odoo import models, fields, api, _
from odoo.tools.float_utils import float_compare, float_is_zero
import logging
from ast import literal_eval  # Import literal_eval for barcode parsing
from odoo.tools.safe_eval import safe_eval
from collections import defaultdict #, OrderedDict, Counter
import re
#from odoo.exceptions import RedirectWarning, UserError


class StockMove(models.Model):
    _inherit = 'stock.move'

    barcode_lookup = fields.Char(string="Barcode Lookup", help="The barcode or serial number from the invoice line.", readonly=True)
    move_lines_count = fields.Integer(
        string='Lines Count',
        compute='_compute_move_lines_count',
        store=False,
    )

    @api.depends('move_line_ids')
    def _compute_move_lines_count(self):
        for record in self:
            record.move_lines_count = len(record.move_line_ids)
            
    def _action_confirm_en(self, merge=True, merge_into=False):
        # Call the existing logic for stock move confirmation
        moves = self._action_confirm_roll(merge=merge, merge_into=merge_into)

        # Process only moves that are part of tracked products and have roll set to False
        tracked_moves = moves.filtered(lambda m: m.product_id.tracking == 'serial' and not m.roll)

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
            
            barcodes = []
            for barcode_entry in barcode_list:
                # Ensure the entry is a string
                if isinstance(barcode_entry, str):
                    # Use regular expression to extract the barcode
                    match = re.match(r"^(.*?)-\d+(\.\d+)?$", barcode_entry.strip())
                    if match:
                        # The first group is the barcode
                        barcode = match.group(1).strip()
                        if barcode:  # Ensure barcode is not empty
                            barcodes.append(barcode)

            # Fetch or create lots for the barcodes
            lots = {}
            for barcode in barcodes:
                lot = self.env['stock.lot'].search([
                    ('name', '=', barcode),
                    ('product_id', '=', move.product_id.id)
                ], limit=1)

                # Store the lot in the dictionary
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
                #    _logger.warning(f"Not enough move lines to assign barcode {barcode} for move {move.id}")

        # Return confirmed moves
        return moves

    

    def _action_confirm_roll(self, merge=True, merge_into=False):
        """ Confirms stock move or puts it in waiting if it's linked to another move.
        :param: merge: According to this boolean, a newly confirmed move will be merged
        in another move of the same picking sharing its characteristics.
        """
        # Use OrderedSet of id (instead of recordset + |= ) for performance
        move_create_proc, move_to_confirm, move_waiting = OrderedSet(), OrderedSet(), OrderedSet()
        to_assign = defaultdict(OrderedSet)
        for move in self:
            if move.state != 'draft':
                continue
            # if the move is preceded, then it's waiting (if preceding move is done, then action_assign has been called already and its state is already available)
            if move.move_orig_ids:
                move_waiting.add(move.id)
            else:
                if move.procure_method == 'make_to_order':
                    move_create_proc.add(move.id)
                else:
                    move_to_confirm.add(move.id)
            if move._should_be_assigned():
                key = (move.group_id.id, move.location_id.id, move.location_dest_id.id)
                to_assign[key].add(move.id)

        move_create_proc, move_to_confirm, move_waiting = self.browse(move_create_proc), self.browse(move_to_confirm), self.browse(move_waiting)

        # create procurements for make to order moves
        procurement_requests = []
        for move in move_create_proc:
            values = move._prepare_procurement_values()
            origin = move._prepare_procurement_origin()
            procurement_requests.append(self.env['procurement.group'].Procurement(
                move.product_id, move.product_uom_qty, move.product_uom,
                move.location_id, move.rule_id and move.rule_id.name or "/",
                origin, move.company_id, values))
        self.env['procurement.group'].run(procurement_requests, raise_user_error=not self.env.context.get('from_orderpoint'))

        move_to_confirm.write({'state': 'confirmed'})
        (move_waiting | move_create_proc).write({'state': 'waiting'})
        # procure_method sometimes changes with certain workflows so just in case, apply to all moves
        (move_to_confirm | move_waiting | move_create_proc).filtered(lambda m: m.picking_type_id.reservation_method == 'at_confirm')\
            .write({'reservation_date': fields.Date.today()})

        # assign picking in batch for all confirmed move that share the same details
        for moves_ids in to_assign.values():
            self.browse(moves_ids).with_context(clean_context(self.env.context))._action_assign_en()
        new_push_moves = self.filtered(lambda m: not m.picking_id.immediate_transfer)._push_apply()
        self._check_company()
        moves = self
        if merge:
            moves = self._merge_moves(merge_into=merge_into)

        # Transform remaining move in return in case of negative initial demand
        neg_r_moves = moves.filtered(lambda move: float_compare(
            move.product_uom_qty, 0, precision_rounding=move.product_uom.rounding) < 0)
        for move in neg_r_moves:
            move.location_id, move.location_dest_id = move.location_dest_id, move.location_id
            orig_move_ids, dest_move_ids = [], []
            for m in move.move_orig_ids | move.move_dest_ids:
                from_loc, to_loc = m.location_id, m.location_dest_id
                if float_compare(m.product_uom_qty, 0, precision_rounding=m.product_uom.rounding) < 0:
                    from_loc, to_loc = to_loc, from_loc
                if to_loc == move.location_id:
                    orig_move_ids += m.ids
                elif move.location_dest_id == from_loc:
                    dest_move_ids += m.ids
            move.move_orig_ids, move.move_dest_ids = [(6, 0, orig_move_ids)], [(6, 0, dest_move_ids)]
            move.product_uom_qty *= -1
            if move.picking_type_id.return_picking_type_id:
                move.picking_type_id = move.picking_type_id.return_picking_type_id
            # We are returning some products, we must take them in the source location
            move.procure_method = 'make_to_stock'
        neg_r_moves._action_assign_en()

        # call `_action_assign_en` on every confirmed move which location_id bypasses the reservation + those expected to be auto-assigned
        moves.filtered(lambda move: not move.picking_id.immediate_transfer
                    and move.state in ('confirmed', 'partially_available')
                    and (move._should_bypass_reservation()
                            or move.picking_type_id.reservation_method == 'at_confirm'
                            or (move.reservation_date and move.reservation_date <= fields.Date.today())))\
            ._action_assign_en()
        if new_push_moves:
            neg_push_moves = new_push_moves.filtered(lambda sm: float_compare(sm.product_uom_qty, 0, precision_rounding=sm.product_uom.rounding) < 0)
            (new_push_moves - neg_push_moves)._action_confirm_roll()
            # Negative moves do not have any picking, so we should try to merge it with their siblings
            neg_push_moves._action_confirm_roll(merge_into=neg_push_moves.move_orig_ids.move_dest_ids)

        return moves


    def _action_assign_en(self, force_qty=False):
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

        # Identify serial-tracked moves with a true roll field
        #serial_tracked_moves = moves_to_assign.filtered(lambda m: m.product_id.tracking == 'serial' and m.roll)
        serial_tracked_moves = moves_to_assign.filtered(
            lambda m: (m.product_id.tracking == 'serial' and m.roll) or (m.product_id.tracking == 'lot')
        )

        # Process serial-tracked moves first
        for move in serial_tracked_moves:
            rounding = roundings[move]
            missing_reserved_uom_quantity = (move.product_uom_qty - reserved_availability[move])
            missing_reserved_quantity = move.product_uom._compute_quantity(missing_reserved_uom_quantity, move.product_id.uom_id, rounding_method='HALF-UP')

            if move.barcode_lookup:
                # Extract lot names and quantities from barcode_lookup
                lot_qty_pairs = move.barcode_lookup.strip("[]").replace("'", "").split(', ')
                lot_data = {}
                for lot_qty in lot_qty_pairs:
                    lot_name, qty = lot_qty.split('-')
                    lot_data[lot_name] = float(qty)

                # Create move lines based on the extracted lot data
                for lot_name, quantity in lot_data.items():
                    if quantity > 0:
                        move_line_vals = move._prepare_move_line_vals(quantity=quantity)
                        lot_record = self.env['stock.lot'].search([('name', '=', lot_name)], limit=1)
                        
                        if lot_record:
                            move_line_vals.update({
                                'lot_id': lot_record.id,
                                'lot_name': lot_name,
                            })
                            
                        move_line_vals_list.append(move_line_vals)
                        missing_reserved_quantity -= quantity  # Decrement the needed quantity

                        quant_records = self.env['stock.quant'].search([
                            ('product_id', '=', move.product_id.id),
                            ('location_id', '=', move.location_id.id),
                            ('lot_id', '=', lot_record.id)
                        ])
                        for quant in quant_records:
                            quant.reserved_quantity += quantity  # Update reserved quantity
                            quant.write({'reserved_quantity': quant.reserved_quantity})

                if float_is_zero(missing_reserved_quantity, precision_rounding=rounding):
                    assigned_moves_ids.add(move.id)
                    continue

        # Continue with the rest of the logic for non-serial-tracked moves...
        for move in moves_to_assign - serial_tracked_moves:
            rounding = roundings[move]
            if not force_qty:
                missing_reserved_uom_quantity = move.product_uom_qty
            else:
                missing_reserved_uom_quantity = force_qty
            missing_reserved_uom_quantity -= reserved_availability[move]
            missing_reserved_quantity = move.product_uom._compute_quantity(missing_reserved_uom_quantity, move.product_id.uom_id, rounding_method='HALF-UP')

            if move._should_bypass_reservation():
                # Existing logic for bypassing reservation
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
                    for i in range(0, int(missing_reserved_quantity)):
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

    def action_show_details(self):
        """ Returns an action that will open a form view (in a popup) allowing to work on all the
        move lines of a particular move. This form view is used when "show operations" is not
        checked on the picking type.
        """
        self.ensure_one()

        # Choose the view based on conditions
        if self.picking_type_id.show_reserved:
            view = self.env.ref('stock.view_stock_move_operations')
        elif self.product_id.product_tmpl_id.bar_gen and self.product_id.tracking == "lot":
            # Reference your custom view here
            view = self.env.ref('stock_enhance.view_stock_move_nosuggest_operations_lot')
        else:
            view = self.env.ref('stock.view_stock_move_nosuggest_operations')

        # Check if serial numbers need to be generated
        if self.product_id.tracking == "serial" and self.state == "assigned":
            self.next_serial = self.env['stock.lot']._get_next_serial(self.company_id, self.product_id)

        return {
            'name': _('Detailed Operations'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'stock.move',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'res_id': self.id,
            'context': dict(
                self.env.context,
                show_owner=self.picking_type_id.code != 'incoming',
                show_lots_m2o=self.has_tracking != 'none' and (
                    self.picking_type_id.use_existing_lots or 
                    self.state == 'done' or 
                    self.origin_returned_move_id.id
                ),
                show_lots_text=self.has_tracking != 'none' and 
                                self.picking_type_id.use_create_lots and 
                                not self.picking_type_id.use_existing_lots and 
                                self.state != 'done' and 
                                not self.origin_returned_move_id.id,
                show_source_location=self.picking_type_id.code != 'incoming',
                show_destination_location=self.picking_type_id.code != 'outgoing',
                show_package=not self.location_id.usage == 'supplier',
                show_reserved_quantity=self.state != 'done' and 
                                    not self.picking_id.immediate_transfer and 
                                    self.picking_type_id.code != 'incoming'
            ),
        }
   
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
    lot_name = fields.Char(
        string="Lot Name",
        compute="_compute_lot_name",
        store=True,
        readonly=False,
        help="Lot name automatically assigned when conditions are met.",
    )
    
    def _generate_lot_name_sequence(self):
        """Generates the next sequence for stock.lot.serial."""
        return self.env['ir.sequence'].next_by_code('stock.lot.serial')

    @api.depends('qty_done')
    def _compute_lot_name(self):
        """Assign `lot_name` when conditions are met."""
        for move in self:
            if (
                move.product_id
                and move.product_id.product_tmpl_id.bar_gen
                and move.product_id.tracking == 'lot'
                and move.qty_done > 0
            ):
                # Generate sequence and assign to lot_name
                lot_name = self._generate_lot_name_sequence()
                move.lot_name = lot_name

"""
class StockQuants(models.Model):
    _inherit = 'stock.quant'

    def _raise_fix_unreserve_action(self, product_id):
        # Ensure product_id is a valid record
        if not product_id:
            raise UserError(_('Product ID must be provided.'))

        # Always suppress the warning regardless of the picking origin
        return  # Return early to suppress any warning logic

        # The original warning logic is commented out and will not be executed
        action = self.env.ref('stock.stock_quant_stock_move_line_desynchronization', raise_if_not_found=False)
        if action and self.user_has_groups('base.group_system'):
            msg = _(
                'It is not possible to reserve more products of %s than you have in stock.\n\n'
                'You can fix the discrepancies by clicking on the button below.\n'
                'The correction will remove the reservation of the impacted operations on all companies.\n'
                'If the error persists, or you see this message appear often, '
                'please submit a Support Ticket at https://www.odoo.com/help',
                product_id.display_name
            )
            raise RedirectWarning(msg, action.id, _('Fix discrepancies'))





    def _action_confirm_en(self, merge=True, merge_into=False):
        # Call the existing logic for stock move confirmation
        moves = super(StockMove, self)._action_confirm_roll(merge=merge, merge_into=merge_into)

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
            
            barcodes = []
            for barcode_entry in barcode_list:
                # Ensure the entry is a string
                if isinstance(barcode_entry, str):
                    # Use regular expression to extract the barcode
                    match = re.match(r"^(.*?)-\d+(\.\d+)?$", barcode_entry.strip())
                    if match:
                        # The first group is the barcode
                        barcode = match.group(1).strip()
                        if barcode:  # Ensure barcode is not empty
                            barcodes.append(barcode)

            # Clean and process barcodes from the parsed list
            #barcodes = [barcode.strip() for barcode in barcode_list if isinstance(barcode, str) and barcode.strip()]

            # Fetch or create lots for the barcodes
            lots = {}
            for barcode in barcodes:
                lot = self.env['stock.lot'].search([
                    ('name', '=', barcode),
                    ('product_id', '=', move.product_id.id)
                ], limit=1)

                #if not lot:
                #    lot = self.env['stock.lot'].create({
                #        'name': barcode,
                #        'product_id': move.product_id.id,
                #        'company_id': move.company_id.id,
                #    })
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
            # insert here logic to create more stock.move lines to match barcodes and then find a way to assign
            # respective quantities to barcodes        
                #else:
                    # Log a warning if there are more barcodes than move lines
                    #_logger.warning(f"Not enough move lines to assign barcode {barcode} for move {move.id}")

        # Return confirmed moves
        return moves

""" 