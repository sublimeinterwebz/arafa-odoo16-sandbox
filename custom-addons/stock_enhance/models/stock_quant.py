from odoo import models, api, fields, _
from odoo.exceptions import ValidationError
from odoo.tools import float_compare
from odoo.osv import expression


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    # The new field mirroring the original, marked as strictly read-only
    x_inventory_quantity_display = fields.Float(
        string='On Hand Quantity',
        digits='Product Unit of Measure',
        compute='_compute_x_inventory_quantity_display',
        readonly=True,
        store=False # Keeps it lightweight; computes on the fly
    )

    # The field is read-only and non-stored by default because it is a pure compute field
    free_qty = fields.Float(
        string="Free Qty", 
        compute="_compute_free_qty",
        digits='Product Unit of Measure'
    )

    @api.depends('inventory_quantity_auto_apply', 'reserved_quantity')
    def _compute_free_qty(self):
        for quant in self:
            quant.free_qty = quant.inventory_quantity_auto_apply - quant.reserved_quantity

    @api.depends('inventory_quantity_auto_apply')
    def _compute_x_inventory_quantity_display(self):
        for quant in self:
            # Safely grab the value regardless of the user's group restrictions
            quant.x_inventory_quantity_display = quant.inventory_quantity_auto_apply

    @api.model
    def _get_view(self, view_id=None, view_type='tree', **options):
        """ Dynamically remove editability for non-managers """
        arch, view = super()._get_view(view_id, view_type, **options)
        
        # Check if the user is NOT a manager and we are looking at a tree view
        if view_type == 'tree' and not self.env.user.has_group('stock.group_stock_manager'):
            # Locate the <tree> tag and strip/modify attributes
            node = arch
            if node.tag == 'tree':
                node.set('editable', '')  # Remove inline editing
                node.set('create', '0')   # Disable Create button
                node.set('delete', '0')   # Disable Delete button
                node.set('import', '0')   # Disable Import button
                
        return arch, view

    @api.constrains('quantity')
    def check_quantity(self):
        # MODIFIED: Enforce unique serial rule on INTERNAL locations, EXCEPT where roll_value is True
        sn_quants = self.filtered(
            lambda q: q.product_id.tracking == 'serial' 
            and q.location_id.usage == 'internal' 
            and q.lot_id
            and not q.roll_value  # <--- EXEMPTION ADDED HERE
        )
        
        if not sn_quants:
            return
            
        domain = expression.OR([
            [('product_id', '=', q.product_id.id), ('location_id', '=', q.location_id.id), ('lot_id', '=', q.lot_id.id)]
            for q in sn_quants
        ])
        
        # We must also ensure the read_group does not sum up existing records that are marked as roll_value
        # if those existing records shouldn't count against the limit.
        domain = expression.AND([domain, [('roll_value', '=', False)]]) # <--- EXCLUDES EXEMPTED QUANTS FROM THE DB SUM
        
        groups = self.read_group(
            domain,
            ['quantity'],
            ['product_id', 'location_id', 'lot_id'],
            orderby='id',
            lazy=False,
        )
        
        for group in groups:
            product = self.env['product.product'].browse(group['product_id'][0])
            lot = self.env['stock.lot'].browse(group['lot_id'][0])
            uom = product.uom_id
            
            if float_compare(abs(group['quantity']), 1, precision_rounding=uom.rounding) > 0:
                raise ValidationError(_(
                    'The serial number has already been assigned inside your physical inventory: \n '
                    'Product: %s, Serial Number: %s'
                ) % (product.display_name, lot.name))