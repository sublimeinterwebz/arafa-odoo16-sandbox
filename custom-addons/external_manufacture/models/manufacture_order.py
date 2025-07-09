from odoo import models, fields, api,_
from odoo.exceptions import UserError

class ManufactureOrder(models.Model):
    _name = 'manufacture.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Manufacture Order'
    _rec_name = 'order_name'


    order_name = fields.Char(string="Reference", readonly=True, copy=False, index=True)
    custom_id = fields.Integer(string="Custom ID")
    order_date = fields.Date(string="Order Date", default=fields.Date.today)
    description = fields.Text(string="Description")
    responsible_user_id = fields.Many2one('res.users', string="Responsible User")

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('cancelled', 'Cancelled'),
            ('delivered', 'Out for Delivery'),
            ('in_progress', 'In progress'),
            ('receipt', 'Recieved'),
            ('finalized', 'Finalized')
        ], 
        
        string="State", 
        default='draft'
    )

    material_cost = fields.Float(string="Material Cost", compute='_compute_material_cost', store=True)
    service_cost = fields.Float(string="Service Cost", compute='_compute_service_cost', store=True)
    value_out = fields.Float(string="Manufactured Goods Value", compute='_compute_value', store=True)
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True)
    

    lines_in_ids = fields.One2many(
        'manufacture.order.lines.in',
        'mo_id',
        string="Manufactured Items"
    )

    lines_in_ids_2 = fields.One2many(
        'manufacture.order.lines.in',
        'mo_id',
        string="Lines (for edit)",
    )

    lines_out_ids = fields.One2many(
        'manufacture.order.lines.out',
        'mo_id',
        string="Raw Materials"
    )

    service_lines_ids = fields.One2many(
        'manufacture.order.lines.service',
        'mo_id',
        string="Manufacturing Services"
    )

    @api.depends('material_cost', 'service_cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = (
                (record.material_cost or 0.0) +
                (record.service_cost or 0.0) 
            )

    @api.model
    def create(self, vals):
        record = super(ManufactureOrder, self).create(vals)
        # Set order_name to MO-<record id>
        record.order_name = f"MO-{record.id:05d}"
        return record

    @api.depends('lines_out_ids.total_cost')
    def _compute_material_cost(self):
        for record in self:
            record.material_cost = sum(line.total_cost for line in record.lines_out_ids)

    @api.depends('service_lines_ids.total_cost')
    def _compute_service_cost(self):
        for record in self:
            record.service_cost = sum(line.total_cost for line in record.service_lines_ids)

    @api.depends('lines_in_ids.total_cost')
    def _compute_value(self):
        for record in self:
            record.value_out = sum(line.total_cost for line in record.lines_in_ids)


    def action_create_delivery(self):
        StockPicking = self.env['stock.picking']
        StockMove = self.env['stock.move']
        
        production_location = self.env['stock.location'].search([('usage', '=', 'production')], limit=1)
        if not production_location:
            raise UserError("No production location found. Please check your warehouse configuration.")

        for order in self:
            lines_to_process = order.lines_out_ids.filtered(lambda l: not l.move_id and l.warehouse_id)
            if not lines_to_process:
                continue

            warehouse_map = {}
            for line in lines_to_process:
                warehouse_map.setdefault(line.warehouse_id.id, []).append(line)

            any_picking_created = False  # Track if a picking was created for this order

            for warehouse_id, lines in warehouse_map.items():
                warehouse = self.env['stock.warehouse'].browse(warehouse_id)

                if not warehouse.out_type_id or not warehouse.lot_stock_id:
                    raise UserError(f"Warehouse '{warehouse.display_name}' is missing required stock configuration.")

                picking = StockPicking.create({
                    'picking_type_id': warehouse.out_type_id.id,
                    'location_id': warehouse.lot_stock_id.id,
                    'location_dest_id': production_location.id,
                    'from_emo': True,
                    'origin': order.order_name or 'Manufacture Order',
                })

                for line in lines:
                    move = StockMove.create({
                        'name': line.product_id.display_name,
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.ordered_qty,
                        'product_uom': line.product_id.uom_id.id,
                        'location_id': warehouse.lot_stock_id.id,
                        'location_dest_id': production_location.id,
                        'picking_id': picking.id,
                    })
                    line.move_id = picking.id

                picking.action_confirm()
                picking.action_assign()
                any_picking_created = True

            # Change order state if at least one picking was created
            if any_picking_created and order.state == 'draft':
                order.state = 'delivered'

    def action_mark_in_progress(self):
        StockPicking = self.env['stock.picking']
        StockMove = self.env['stock.move']
        stock_location_prod = self.env['stock.location'].search([('usage', '=', 'production')], limit=1)
        if not stock_location_prod:
            raise UserError("No production location found. Please check your warehouse configuration.")

        for order in self:
            # Step 1: Check outgoing deliveries are all completed
            incomplete_lines = order.lines_out_ids.filtered(
                lambda line: not line.move_id or line.move_id.state != 'done'
            )
            if incomplete_lines:
                raise UserError("You cannot mark as In Progress while some Material deliveries are not yet finalized.")

            # Step 2: Check there are incoming lines
            if not order.lines_in_ids:
                raise UserError("Cannot proceed to In Progress: No manufactured product lines defined.")

            # ✅ Step 3 (moved up): Add zero-expected_qty lines to lines_in_ids for each product in lines_out_ids,
            # only if that product doesn't already exist in lines_in_ids
            existing_product_ids = {line.product_id.id for line in order.lines_in_ids}

            for out_line in order.lines_out_ids:
                if out_line.product_id.id not in existing_product_ids:
                    order.lines_in_ids.create({
                        'mo_id': order.id,
                        'product_id': out_line.product_id.id,
                        'expected_qty': 0.0,
                        'warehouse_id': out_line.warehouse_id.id,
                        'cost': out_line.cost,
                        # add any other required fields if needed
                    })

            # ✅ Step 4: Group lines_in by warehouse (after new lines are added)
            lines_by_warehouse = {}
            for line in order.lines_in_ids:
                if not line.warehouse_id:
                    raise UserError("Warehouse must be set on all manufactured items.")
                lines_by_warehouse.setdefault(line.warehouse_id.id, []).append(line)

            for warehouse_id, lines in lines_by_warehouse.items():
                warehouse = self.env['stock.warehouse'].browse(warehouse_id)

                if not warehouse.in_type_id or not warehouse.lot_stock_id:
                    raise UserError(f"Warehouse '{warehouse.display_name}' is missing incoming route configuration.")

                picking = StockPicking.create({
                    'picking_type_id': warehouse.in_type_id.id,
                    'location_id': stock_location_prod.id,
                    'location_dest_id': warehouse.lot_stock_id.id,
                    'from_emo': True,
                    'origin': order.order_name or 'Manufacture Order',
                })

                for line in lines:
                    StockMove.create({
                        'name': line.product_id.display_name,
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.expected_qty,
                        'product_uom': line.product_id.uom_id.id,
                        'location_id': stock_location_prod.id,
                        'location_dest_id': warehouse.lot_stock_id.id,
                        'picking_id': picking.id,
                    })

                    # Link line to picking
                    line.picking_id = picking.id

                picking.action_confirm()


            # Step 5: Finally mark MO as in progress
            order.state = 'in_progress'

    def action_back_to_delivered(self):
        self.ensure_one()
        if self.state != 'in_progress':
            raise UserError("Only orders in progress can be reverted.")
        
        return {
            'name': 'Confirm Revert to Delivered',
            'type': 'ir.actions.act_window',
            'res_model': 'confirm.back.to.delivered.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_manufacture_order_id': self.id},
        }

    def action_reset_to_draft(self):
        StockPicking = self.env['stock.picking']
        
        for order in self:
            if order.state != 'delivered':
                raise UserError("You can only reset to Draft when the MO is in Delivered state.")

            # Collect all pickings from lines_out_ids
            pickings = order.lines_out_ids.mapped('move_id').filtered(lambda p: p)

            # Check for any validated pickings
            validated_pickings = pickings.filtered(lambda p: p.state == 'done')
            if validated_pickings:
                raise UserError(
                    "Cannot reset to Draft because some delivery pickings have already been validated."
                )

            # Delete unvalidated pickings and unset move_id in lines
            for line in order.lines_out_ids:
                if line.move_id and line.move_id.state != 'done':
                    line.move_id.unlink()
                    line.move_id = False

            # Reset state
            order.state = 'draft'

    def action_finalize_receipt(self):
        for mo in self:
            if mo.state != 'receipt':
                raise UserError("Only MOs in 'receipt' state can be finalized.")

            # Step 1: Validate incoming pickings
            receipt_pickings = mo.lines_in_ids.mapped('picking_id').filtered(
                lambda p: p.state in ['confirmed', 'assigned'] and p.is_receipt and p.from_emo
            )

            not_finalized_pickings = receipt_pickings.filtered(lambda p: not p.emo_done)

            if not receipt_pickings:
                raise UserError("No receipt pickings to validate for this MO.")
            
            if not_finalized_pickings:
                picking_names = ', '.join(not_finalized_pickings.mapped('name'))
                raise UserError(f"The following incoming pickings must be finalized before proceeding:\n{picking_names}")

            for picking in receipt_pickings:
                picking.action_assign()

                for move in picking.move_ids:
                    line_in = mo.lines_in_ids.filtered(
                        lambda l: l.product_id == move.product_id and l.picking_id == picking
                    )
                    if line_in:
                        cost = line_in.cost
                        move.price_unit = cost

                        if move.product_id.cost_method == 'standard':
                            move.product_id.sudo().with_context(force_company=move.company_id.id).standard_price = cost

            # Step 2: Finalize receipts
            receipt_pickings.with_context(skip_sanity_check=True)._action_done()

            # Step 3: Create bills per vendor from service lines
            vendor_groups = {}
            for line in mo.service_lines_ids:
                if not line.vendor_id:
                    continue
                vendor_groups.setdefault(line.vendor_id, []).append(line)

            for vendor, lines in vendor_groups.items():
                invoice_vals = {
                    'move_type': 'in_invoice',
                    'partner_id': vendor.id,
                    'invoice_date': fields.Date.context_today(mo),
                    'invoice_origin': mo.order_name,
                    'ref': mo.order_name,
                    'invoice_line_ids': [],
                }

                invoice_lines = []
                for line in lines:
                    if not line.product_id:
                        continue

                    expense_account = (
                        line.product_id.property_account_expense_id.id or
                        line.product_id.categ_id.property_account_expense_categ_id.id
                    )
                    if not expense_account:
                        raise UserError(f"Missing expense account for product {line.product_id.display_name}.")

                    invoice_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'name': f"{line.product_id.display_name} (MO {mo.order_name})",
                        'quantity': line.quantity or 1.0,  
                        'price_unit': line.cost,
                        'account_id': expense_account,
                    }))

                invoice_vals['invoice_line_ids'] = invoice_lines
                bill = self.env['account.move'].create(invoice_vals)

                # Optional: post the bill automatically
                bill.action_post()

                # Link each service line to the bill
                for line in lines:
                    line.account_move_id = bill.id

            # Step 4: Validate cost vs value and post accounting adjustment if needed
            mo.post_external_manufacturing_difference()

            # Finalize the MO
            mo.state = 'finalized'
    
    def post_external_manufacturing_difference(self):
        for mo in self:
            cost = mo.total_cost
            value = mo.value_out
            difference = cost - value

            if difference < 0:
                raise UserError(_("Cannot finalize: Finished goods value (%s) exceeds total manufacturing cost (%s).") % (value, cost))

            elif difference > 0:
                # Get accounts from settings
                company = self.env.company
                expense_account = company.external_manufacturing_expense_account_id
                offset_account = company.external_manufacturing_offset_account_id

                if not expense_account or not offset_account:
                    raise UserError(_("Please configure the External Manufacturing Expense and Offset accounts in Inventory settings."))

                move = self.env['account.move'].create({
                    'ref': _('External Manufacturing Adjustment for MO %s') % mo.order_name,
                    'move_type': 'entry',
                    'date': fields.Date.context_today(self),
                    'journal_id': self.env['account.journal'].search([('type', '=', 'general')], limit=1).id,
                    'line_ids': [
                        (0, 0, {
                            'name': _('Manufacturing Cost Adjustment'),
                            'account_id': expense_account.id,
                            'debit': difference,
                            'credit': 0.0,
                        }),
                        (0, 0, {
                            'name': _('Manufacturing Offset'),
                            'account_id': offset_account.id,
                            'debit': 0.0,
                            'credit': difference,
                        }),
                    ]
                })
                move.action_post()

                mo.message_post(
                    body=_("A difference of %.2f was detected and posted. Debit: %s, Credit: %s") % (
                        difference,
                        expense_account.display_name,
                        offset_account.display_name
                    )
                )
    
    def unlink(self):
        for mo in self:
            if mo.state != 'draft':
                raise UserError("You can only delete a manufacturing order in the 'draft' state.")

            # Manually unlink related child records
            mo.lines_in_ids.unlink()
            mo.lines_out_ids.unlink()
            mo.service_lines_ids.unlink()
            # Add any other child models here

        # Call super AFTER deleting child records
        return super().unlink()


#==============confirmation wizard====================================================================

class ConfirmBackToDeliveredWizard(models.TransientModel):
    _name = 'confirm.back.to.delivered.wizard'
    _description = 'Confirm Revert to Delivered and Delete Pickings'

    manufacture_order_id = fields.Many2one('manufacture.order', required=True)

    def confirm_action(self):
        order = self.manufacture_order_id
        if order.state != 'in_progress':
            raise UserError("Only orders in progress can be reverted.")

        lines_with_picking = order.lines_in_ids.filtered(lambda l: l.picking_id)
        pickings_to_delete = lines_with_picking.mapped('picking_id').filtered(lambda p: p.state != 'done')

        if not pickings_to_delete:
            raise UserError("No deletable pickings found. Only non-done pickings can be deleted.")

        pickings_to_delete.unlink()
        lines_with_picking.write({'picking_id': False})
        order.state = 'delivered'
