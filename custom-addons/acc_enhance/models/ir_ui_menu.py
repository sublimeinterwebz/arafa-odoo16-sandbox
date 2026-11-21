from odoo import models


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def _filter_visible_menus(self):
        menus = super()._filter_visible_menus()
        if self.env.user.has_group('acc_enhance.group_hide_lots_serials'):
            hidden_menus = self.env['ir.ui.menu']
            for xmlid in (
                'stock.menu_action_production_lot_form',
                'mrp.menu_mrp_traceability',
            ):
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                if menu:
                    hidden_menus |= menu
            lot_action = self.env.ref('stock.action_production_lot_form', raise_if_not_found=False)
            if lot_action:
                hidden_menus |= menus.filtered(
                    lambda m: m.action and m.action._name == lot_action._name and m.action.id == lot_action.id
                )
            menus = menus - hidden_menus
        return menus
