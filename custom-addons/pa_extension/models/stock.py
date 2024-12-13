from odoo.tools.float_utils import float_compare
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from odoo.osv import expression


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




class StockQuant(models.Model):
    _inherit = 'stock.quant'

    roll = fields.Boolean(
        string='Roll',
        compute='_compute_roll_value',
        store=True
    )

    @api.depends('product_id')
    def _compute_roll_value(self):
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
                lambda q: q.product_id.id == product.id and q.lot_id.id == lot.id and q.roll
            )
            if quant_with_roll:
                continue
            
            # Validate the quantity for other products
            if float_compare(abs(group['quantity']), 1, precision_rounding=uom.rounding) > 0:
                raise ValidationError(
                    _('The serial number has already been assigned: \n Product: %s, Serial Number: %s') 
                    % (product.display_name, lot.name)
                )
