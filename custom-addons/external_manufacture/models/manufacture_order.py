from odoo import models, fields, api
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
    other_cost = fields.Float(string="Other Costs")
    total_cost = fields.Float(string="Total Cost", compute="_compute_total_cost", store=True)

    lines_in_ids = fields.One2many(
        'manufacture.order.lines.in',
        'mo_id',
        string="Manufactured Items"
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

    @api.depends('material_cost', 'service_cost', 'other_cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = (
                (record.material_cost or 0.0) +
                (record.service_cost or 0.0) +
                (record.other_cost or 0.0)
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

            # Step 3: Group lines_in by warehouse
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

            # Step 4: Finally mark MO as in progress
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
