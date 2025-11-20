from odoo import models, api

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
