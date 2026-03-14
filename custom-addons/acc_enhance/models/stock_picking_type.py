from odoo import models, api, _

class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    def action_user_warehouses(self):
        """
        Return dynamic action showing only operation types in warehouses
        the user is allowed to access (allowed_warehouse_ids).
        If no allowed warehouses → show nothing.
        If full warehouse access (optional group) → show all.
        """

        # OPTIONAL: if you want a group that bypasses filtering
        allow_all_xmlid = "acc_enhance.group_allow_all_warehouses"

        # User’s assigned warehouses
        allowed_warehouses = self.env.user.allowed_warehouse_ids.ids

        if allow_all_xmlid and self.env.user.has_group(allow_all_xmlid):
            domain = []  # show all warehouses
        else:
            if allowed_warehouses:
                domain = [('warehouse_id', 'in', allowed_warehouses)]
            else:
                # no warehouses assigned → return empty result
                domain = [('id', '=', 0)]

        action = {
            'type': 'ir.actions.act_window',
            'name': _('Inventory Overview'),
            'res_model': 'stock.picking.type',
            'view_mode': 'kanban,form',
            'domain': domain,
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    Create a new operation type
                </p>
                <p>
                    Operation types are filtered based on your assigned warehouses.
                </p>
            """,
        }
        return action

    @api.model
    def action_picking_tree_allowed_warehouses(self):
        """
        Dynamic Transfers action filtered by user's allowed warehouses.
        Replicates the same behavior and logic as action_user_warehouses().
        """

        # OPTIONAL: group that bypasses filtering
        allow_all_xmlid = "acc_enhance.group_allow_all_warehouses"

        # User's assigned warehouses
        allowed_warehouses = self.env.user.allowed_warehouse_ids.ids

        # Apply same logic as the first method
        if allow_all_xmlid and self.env.user.has_group(allow_all_xmlid):
            domain = []  # full access → show all transfers

        else:
            if allowed_warehouses:
                # Filter pickings whose picking type belongs to allowed warehouses
                domain = [('picking_type_id.warehouse_id', 'in', allowed_warehouses)]
            else:
                # No warehouses assigned → show nothing
                domain = [('id', '=', 0)]

        # Build action (same structure, just for stock.picking)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Transfers',
            'res_model': 'stock.picking',
            'view_mode': 'tree,kanban,form,calendar',
            'domain': domain,
            'context': {
                'contact_display': 'partner_address',
                'default_company_id': self.env.user.company_id.id
            },
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    No transfer found. Let's create one!
                </p>
                <p>
                    Transfers are filtered based on your assigned warehouses.
                </p>
            """,
        }

        return action
