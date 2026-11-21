from odoo import api, models, fields

class StockQuant(models.Model):
    _inherit = 'stock.quant'

    @api.model
    def action_view_inventory(self):
        """
        Dynamic inventory view filtered by user allowed warehouses.
        - If user has full access → show everything.
        - If user has assigned warehouses → show locations of those warehouses only.
        - If user has none → show nothing.
        """

        # Optional full access group
        allow_all_xmlid = "acc_enhance.group_allow_all_warehouses"

        # User's allowed warehouses (your config logic)
        allowed_warehouses = self.env.user.allowed_warehouse_ids

        # Full access group?
        if allow_all_xmlid and self.env.user.has_group(allow_all_xmlid):
            domain = []   # show all quants

        else:
            if allowed_warehouses:
                # Get internal locations belonging to allowed warehouses
                allowed_locations = self.env['stock.location'].search([
                    ('usage', '=', 'internal'),
                    ('warehouse_id', 'in', allowed_warehouses.ids),
                ]).ids

                domain = [('location_id', 'in', allowed_locations)]
            else:
                # No warehouse assigned → show nothing
                domain = [('id', '=', 0)]

        # Return dynamic action
        return {
            'name': 'Inventory',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.quant',
            'view_mode': 'tree,form',
            'domain': domain,
            'context': {'search_default_internal_loc': 1},
        }

    location_id = fields.Many2one(
        'stock.location',
        'Location',
        domain=lambda self: self._domain_location_id(),
        auto_join=True, ondelete='restrict',
        required=True, index=True, check_company=True
    )

    def _domain_location_id(self):
        base_domain = []
        if self._is_inventory_mode():
            base_domain = [('usage', 'in', ['internal', 'transit'])]

        user = self.env.user
        allow_all_xmlid = "acc_enhance.group_allow_all_warehouses"

        # Full access → return base domain only
        if user.has_group(allow_all_xmlid):
            return base_domain

        allowed_wh = user.allowed_warehouse_ids
        all_wh = self.env['stock.warehouse'].search([])

        # Disallowed warehouses = all - allowed
        disallowed_wh = all_wh - allowed_wh
        disallowed_root_locations = disallowed_wh.mapped('view_location_id')

        if not disallowed_root_locations:
            return base_domain

        # Exclude the entire tree of disallowed warehouses
        # Domain equivalent to:
        # id NOT child_of disallowed_roots
        restriction = [
            '!', ('id', 'child_of', disallowed_root_locations.ids)
        ]

        return base_domain + restriction

    @api.model
    def _get_view(self, view_id=None, view_type='tree', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'tree' and self.env.user.has_group('acc_enhance.group_hide_lots_serials'):
            for field_node in arch.xpath("//field[@name='lot_id']"):
                field_node.set('invisible', '1')
                field_node.attrib.pop('optional', None)
        return arch, view
