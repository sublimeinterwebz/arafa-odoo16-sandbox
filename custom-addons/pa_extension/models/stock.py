from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from odoo.osv import expression
from odoo.exceptions import UserError
from odoo.tools import OrderedSet
from collections import Counter


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    roll = fields.Boolean(
        string='Roll',
        compute='_compute_roll',
        store=True,
        help="Indicates whether the 'roll' attribute is set for the product variant."
    )
    is_duplicate = fields.Boolean(
        string='Is Duplicate',
        default=False,
        help="Indicates whether this move line is a duplicate in the same based on the lot name."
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

    @api.onchange('lot_name', 'lot_id')
    def _onchange_serial_number(self):
        """ When the user is encoding a move line for a tracked product, we apply some logic to
        help him. This includes:
            - automatically switch `qty_done` to 1.0
            - warn if he has already encoded `lot_name` in another move line
            - warn (and update if appropriate) if the SN is in a different source location than selected
        """ 
        res = {}
        if self.product_id.tracking == 'serial':
            if not self.qty_done:
                self.qty_done = 1

            message = None
            if self.lot_name or self.lot_id:
                move_lines_to_check = self._get_similar_move_lines() - self
                if self.lot_name:
                    counter = Counter([line.lot_name for line in move_lines_to_check])
                    if counter.get(self.lot_name) and counter[self.lot_name] > 1:
                        #INSERT CODE HERE TO SET IS_DUPLICATE TO TRUE FOR THE 2ND DUPLICATE
                        self.is_duplicate = True
                            
                    elif not self.lot_id:
                        lots = self.env['stock.lot'].search([
                            ('product_id', '=', self.product_id.id),
                            ('name', '=', self.lot_name),
                            ('company_id', '=', self.company_id.id)
                        ])
                        quants = lots.quant_ids.filtered(
                            lambda q: q.quantity != 0 and q.location_id.usage in ['customer', 'internal', 'transit']
                        )
                        lots_with_qty = lots.filtered(lambda l: l.product_qty != 0)
                        # Ensure warning triggers only when `roll` is not true
                        if lots_with_qty and not self.roll and self.product_id.tracking != 'lot':
                            message = _(
                                'Serial number (%s) already exists in location(s): %s. Please correct the serial number encoded.',
                                self.lot_name, ', '.join(quants.location_id.mapped('display_name'))
                            )
                elif self.lot_id:
                    counter = Counter([line.lot_id.id for line in move_lines_to_check])
                    if counter.get(self.lot_id.id) and counter[self.lot_id.id] > 1:
                        message = _('You cannot use the same serial number twice. Please correct the serial numbers encoded.')
                    else:
                        # Check if in correct source location
                        message, recommended_location = self.env['stock.quant'].sudo()._check_serial_number(
                            self.product_id,
                            self.lot_id,
                            self.company_id,
                            self.location_id,
                            self.picking_id.location_id
                        )
                        if recommended_location:
                            self.location_id = recommended_location
            if message:
                res['warning'] = {'title': _('Warning'), 'message': message}
        return res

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

 
    