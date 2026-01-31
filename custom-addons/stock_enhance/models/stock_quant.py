from odoo import models, api

class StockQuant(models.Model):
    _inherit = 'stock.quant'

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