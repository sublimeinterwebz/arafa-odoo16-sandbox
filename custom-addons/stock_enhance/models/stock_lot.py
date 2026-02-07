from odoo import models, api, fields, _

class StockLot(models.Model):
    _inherit = 'stock.lot'

    @api.model
    def _get_view(self, view_id=None, view_type='tree', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        
        # Apply restrictions to both Tree and Form views
        if view_type in ['tree', 'form'] and not self.env.user.has_group('stock.group_stock_manager'):
            node = arch
            if node.tag in ['tree', 'form']:
                # Common restrictions
                node.set('create', '0')
                node.set('delete', '0')
                
                # Form-specific: Remove the Edit button
                if view_type == 'form':
                    node.set('edit', '0')
                
                # Tree-specific: Disable inline editing
                if view_type == 'tree':
                    node.set('editable', '')
                
        return arch, view
    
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
