from odoo import models, api, fields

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