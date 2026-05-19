from odoo import api, fields, models
from odoo.tools.float_utils import float_round

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    increase_price = fields.Boolean(
        string="Increase Price?",
        compute="_compute_increase_price",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_increase_price(self):
        for move in self:
            move.increase_price = self.env.user.has_group("acc_enhance.group_invoice_price_user")

    is_lock_group_user = fields.Boolean(
        string="Is Lock Group User",
        compute="_compute_is_lock_group_user",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_is_lock_group_user(self):
        for move in self:
            move.is_lock_group_user = self.env.user.has_group("acc_enhance.group_lock_invoicelines")

    def _create_invoices(self, grouped=False, final=False, date=None):
        # Call super to get the invoices normally
        moves = super()._create_invoices(grouped=grouped, final=final, date=date)

        for order in self:
            for move in moves.filtered(lambda m: m.invoice_origin == order.name):

                # --- New part: Copy team_id & employee_id if present ---
                if order.team_id:
                    move.team_id = order.team_id.id
                if getattr(order, 'employee_id', False):
                    move.employee_id = order.employee_id.id
                if order.pricelist_id:
                    move.pricelist_id = order.pricelist_id.id

                # Find the first picking linked to this sale order
                picking = order.picking_ids.filtered(
                    lambda p: p.state in ['done', 'assigned', 'confirmed']
                )[:1]

                # Only set picking_count if there's any line to invoice
                if any(line.qty_delivered > 0 for line in order.order_line):
                    move.picking_count = 1
                    if picking:
                        move.invoice_picking_id = picking.id

        return moves

    @api.onchange('pricelist_id')
    def _onchange_pricelist_update_lines(self):
        """Update sale order line prices and discounts when pricelist changes in the UI."""
        if not self or not self.pricelist_id:
            # If no pricelist is selected, reset to product's base price & discount
            for line in self.order_line:
                line.price_unit = line.product_id.lst_price
                if hasattr(line.product_id, 'product_discount'):
                    line.discount = line.product_id.product_discount
                else:
                    line.discount = 0.0
            return

        for line in self.order_line:

            # If custom check exists to see if line is not in pricelist
            if hasattr(line, 'is_not_in_pricelist') and line.is_not_in_pricelist():
                line.price_unit = line.product_id.lst_price
                if hasattr(line.product_id, 'product_discount'):
                    line.discount = line.product_id.product_discount
                else:
                    line.discount = 0.0
                continue

            if not line.product_id:
                continue

            # 1) Get final price from the pricelist
            final_price = self.pricelist_id._get_product_price(
                product=line.product_id,
                quantity=line.product_uom_qty or 1.0,
                uom=line.product_uom,
                date=self.date_order or fields.Date.context_today(self),
                partner=self.partner_id,
            ) or 0.0

            # 2) Get base price in correct UoM
            base_price = line.product_id.with_context(
                uom=line.product_uom.id,
                partner_id=self.partner_id.id,
                date=self.date_order or fields.Date.context_today(self),
            ).lst_price or 0.0

            # 3) Apply pricing rules based on discount policy
            if self.pricelist_id.discount_policy == 'without_discount':
                if base_price:
                    discount_pct = (base_price - final_price) / base_price * 100.0
                    discount_pct = float_round(discount_pct, precision_digits=2)
                    discount_pct = max(min(discount_pct, 100.0), -100.0)
                    line.price_unit = base_price
                    line.discount = discount_pct
            else:
                line.price_unit = final_price
                line.discount = 0.0