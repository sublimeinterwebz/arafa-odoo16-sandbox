from odoo import models, api, fields, _
from odoo.exceptions import UserError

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

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            name = vals.get('name')

            if name:
                # Search for ANY existing lot with the same name across all products
                existing_lot = self.search([
                    ('name', '=', name)
                ], limit=1)

                # Block if it exists and has quantity > 0
                if existing_lot and existing_lot.product_qty > 0:
                    raise UserError(_(
                        "The lot/serial number '%(lot_name)s' is already in use with "
                        "a stock balance of %(qty)s (Product: %(product)s).\n"
                        "Duplicate names are not allowed while stock exists."
                    ) % {
                        'lot_name': name,
                        'qty': existing_lot.product_qty,
                        'product': existing_lot.product_id.display_name
                    })
        
        return super(StockLot, self).create(vals_list)

    is_roll = fields.Boolean(
        string="Is Roll", 
        compute="_compute_is_roll", 
        store=False,
        help="Technical flag pulled directly from global product attribute values."
    )

    @api.depends(
        'product_id', 
        'product_id.product_template_attribute_value_ids.product_attribute_value_id.roll'
    )
    def _compute_is_roll(self):
        for lot in self:
            if lot.product_id:
                # 1. Get all template-level attribute values for this variant
                template_attr_lines = lot.product_id.product_template_attribute_value_ids
                
                # 2. Extract the core global 'product.attribute.value' records
                global_attr_values = template_attr_lines.mapped('product_attribute_value_id')
                
                # 3. Check if any of those records have your boolean field set to True
                # Change 'val.roll' to your exact field name if it differs
                lot.is_roll = any(val.roll for val in global_attr_values)
            else:
                lot.is_roll = False
                