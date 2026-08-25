from odoo import models, fields, api,_ , exceptions, Command
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError
import json
from odoo.tools.misc import formatLang
from odoo.tools.float_utils import float_round
import logging
from lxml import etree
from odoo.tools import float_is_zero
from odoo.tools import float_round

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    cn_of_existing_invoice = fields.Boolean(string="Of Existing Invoice?", default=False)

    invoice_date = fields.Date(default=fields.Date.today)

    delivery_date = fields.Datetime(string='Delivery Date',readonly=True)

    grouped_line_ids = fields.One2many(
        'purchase.order.line.grouped',
        'move_id',
        string='Grouped Lines',
        readonly=False
    )
    
    grouped_line_ids_pt = fields.One2many(
        'purchase.order.line.grouped.pt',
        'move_id',
        string='Grouped Lines PT',
        readonly=False
    )

    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('review', 'Pricing Review'),  
            ('posted', 'Posted'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        default='draft',
    )

    hide_post_button = fields.Boolean(compute='_compute_hide_post_button', store=True)

    discount_total = fields.Monetary(string='Discount', compute='_compute_discount_total', store=True)

    amount_before_discount = fields.Monetary(string='Amount Untaxed', compute='_compute_amount_before_discount', store=True)

    custom_line_ids = fields.One2many(
        'account.move.line',      # same related model
        'move_id',                # same foreign key
        string='Pricing Lines',
        copy=False,
        readonly=True,
        domain=[('display_type', 'in', ('product', 'line_section', 'line_note'))],
        states={'draft': [('readonly', False)]},
    )

    credit_note_count = fields.Integer(
        string='Credit Notes',
        compute='_compute_credit_note_count',
        store=False,
    )

    pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Pricelist",
        domain=lambda self: [("id", "in", self.env.user.allowed_pricelist_ids.mapped("pricelist_id").ids)],
    )

    accumulated_discount = fields.Float(string='Accumulated Discount', store=True)

    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string="Warehouse",
        domain=lambda self: [("id", "in", self.env.user.allowed_warehouse_ids.ids)],
        default=lambda self: self._default_allowed_warehouse_id(),
        help="Select the warehouse to determine the correct picking type.",
    )

    def _default_allowed_warehouse_id(self):
        """Pick the first allowed warehouse for the user as default."""
        allowed_whs = self.env.user.allowed_warehouse_ids
        return allowed_whs[0] if allowed_whs else False

    def _default_warehouse_id(self):
        """Disabled old default warehouse logic."""
        return False
    
    def action_view_credit_notes(self):
        self.ensure_one()
        credit_notes = self.env['account.move'].search([
            ('move_type', '=', 'out_refund'),
            ('invoice_origin', '=', self.name),
        ])
        action = self.env.ref('account.action_move_out_refund_type').read()[0]
        if len(credit_notes) == 1:
            action.update({
                'res_id': credit_notes.id,
                'view_mode': 'form',
                'views': [(False, 'form')],
                'target': 'current',
            })
        else:
            action.update({
                'domain': [('id', 'in', credit_notes.ids)],
                'view_mode': 'tree,form',
            })
        return action
    
    @api.depends('invoice_line_ids.price_unit', 'invoice_line_ids.discount', 'invoice_line_ids.tq')
    def _compute_discount_total(self):
        for move in self:
            discount = 0.0
            for line in move.invoice_line_ids:
                original_amount = line.price_unit * line.tq
                # Discount percentage (e.g. 10 for 10%)
                discount += original_amount * (line.discount / 100.0)
            move.discount_total = discount

    @api.depends('invoice_line_ids.price_unit', 'invoice_line_ids.tq')
    def _compute_amount_before_discount(self):
        for move in self:
            total = 0.0
            for line in move.invoice_line_ids:
                # Calculate original line amount (without discount)
                total += line.price_unit * line.tq
            move.amount_before_discount = total


    @api.depends( 'state')
    def _compute_hide_post_button(self):
        for record in self:
            if record.state != 'draft':
                record.hide_post_button = True
            else:
                record.hide_post_button = False
                
    def action_group_lines(self):
        """Groups invoice lines by product variant and handles persistence safely."""
        for move in self:
            grouped_data = {}
            
            # 1. Collect and aggregate data
            for line in move.invoice_line_ids:
                # Skip lines without a product to avoid mandatory field errors
                if not line.product_id:
                    continue
                    
                p_id = line.product_id.id
                if p_id not in grouped_data:
                    grouped_data[p_id] = {
                        'product_template_id': line.product_id.product_tmpl_id.id,
                        'total_quantity': 0.0,
                        'total_price': 0.0,
                        'count': 0.0,
                        'product_discount': 0.0,
                    }
                
                tq_val = line.tq or 0.0
                grouped_data[p_id]['total_quantity'] += tq_val
                grouped_data[p_id]['count'] += 1
                grouped_data[p_id]['total_price'] += line.price_unit * tq_val
                grouped_data[p_id]['product_discount'] += line.discount * tq_val

            # 2. Update or Create
            existing_lines = {line.product_id.id: line for line in move.grouped_line_ids}
            processed_ids = []

            for p_id, data in grouped_data.items():
                qty = data['total_quantity']
                vals = {
                    'total_quantity': qty,
                    'count': data['count'],
                    'bprice': data['total_price'] / qty if qty else 0.0,
                    'product_discount': data['product_discount'] / qty if qty else 0.0,
                }

                if p_id in existing_lines:
                    line_to_update = existing_lines[p_id]
                    line_to_update.write(vals)
                    processed_ids.append(line_to_update.id)
                else:
                    # Explicitly include the mandatory product_template_id here
                    vals.update({
                        'move_id': move.id,
                        'product_id': p_id,
                        'product_template_id': data['product_template_id'],
                    })
                    new_line = self.env['purchase.order.line.grouped'].create(vals)
                    processed_ids.append(new_line.id)

            # 3. Handle Deletion safely
            # If the unlink fails due to RESTRICT dependencies, we clear the values instead
            lines_to_remove = move.grouped_line_ids.filtered(lambda l: l.id not in processed_ids)
            for line in lines_to_remove:
                try:
                    line.unlink()
                except Exception:
                    # If we can't delete it because it's used elsewhere, 
                    # zero it out so it doesn't affect totals.
                    line.write({
                        'total_quantity': 0,
                        'count': 0,
                        'bprice': 0,
                        'product_discount': 0
                    })

    def action_group_lines_by_template(self):
        """Groups invoice lines by product template and handles persistence safely."""
        for move in self:
            grouped_data = {}
            
            # 1. Collect and aggregate data by Product Template
            for line in move.invoice_line_ids:
                # Skip lines without a product or template to avoid mandatory field errors
                if not line.product_id or not line.product_id.product_tmpl_id:
                    continue
                    
                template_id = line.product_id.product_tmpl_id.id
                if template_id not in grouped_data:
                    grouped_data[template_id] = {
                        'total_quantity': 0.0,
                        'total_price': 0.0,
                        'count': 0.0,
                        'product_discount': 0.0,
                    }
                
                tq_val = line.tq or 0.0
                grouped_data[template_id]['total_quantity'] += tq_val
                grouped_data[template_id]['count'] += 1
                grouped_data[template_id]['total_price'] += line.price_unit * tq_val
                grouped_data[template_id]['product_discount'] += line.discount * tq_val

            # 2. Update or Create
            # NOTE: Replace 'grouped_line_pt_ids' with your actual One2many field name in account.move
            existing_lines = {line.product_template_id.id: line for line in move.grouped_line_ids_pt}
            processed_ids = []

            for template_id, data in grouped_data.items():
                qty = data['total_quantity']
                vals = {
                    'total_quantity': qty,
                    'count': data['count'],
                    'bprice': data['total_price'] / qty if qty else 0.0,
                    'product_discount': data['product_discount'] / qty if qty else 0.0,
                }

                if template_id in existing_lines:
                    line_to_update = existing_lines[template_id]
                    line_to_update.write(vals)
                    processed_ids.append(line_to_update.id)
                else:
                    vals.update({
                        'move_id': move.id,
                        'product_template_id': template_id,
                    })
                    new_line = self.env['purchase.order.line.grouped.pt'].create(vals)
                    processed_ids.append(new_line.id)

            # 3. Handle Deletion safely
            lines_to_remove = move.grouped_line_ids_pt.filtered(lambda l: l.id not in processed_ids)
            for line in lines_to_remove:
                try:
                    line.unlink()
                except Exception:
                    # If deletion is restricted by ondelete rules or active dependencies, 
                    # zero it out so it doesn't skew totals or visual data.
                    line.write({
                        'total_quantity': 0,
                        'count': 0,
                        'bprice': 0,
                        'product_discount': 0
                    })
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # ONLY clean lines for Invoices and Credit Notes
            move_type = vals.get('move_type', self.default_get(['move_type']).get('move_type'))
            if move_type in ['out_invoice', 'out_refund']:
                # ONLY clean 'invoice_line_ids' (the product lines)
                # NEVER clean 'line_ids' (the accounting entries)
                if 'invoice_line_ids' in vals and vals['invoice_line_ids']:
                    vals['invoice_line_ids'] = self._clean_empty_product_lines(vals['invoice_line_ids'])
        
        moves = super(AccountMove, self).create(vals_list)
        
        for move in moves:
            if move.state == 'draft' and move.move_type in ['out_invoice', 'out_refund']:
                move.action_group_lines()
                move.action_group_lines_by_template()
            
        return moves
    
    
    def write(self, vals):
        # Apply cleaning ONLY if this move is a customer invoice/refund
        for move in self:
            if move.move_type in ['out_invoice', 'out_refund']:
                if 'invoice_line_ids' in vals and vals['invoice_line_ids']:
                    # We create a local copy of vals to avoid modifying it for other moves in the loop
                    move_vals = dict(vals)
                    move_vals['invoice_line_ids'] = self._clean_empty_product_lines(vals['invoice_line_ids'])
                    super(AccountMove, move).write(move_vals)
                else:
                    super(AccountMove, move).write(vals)
            else:
                # If it's a payment or journal entry, save normally without cleaning
                super(AccountMove, move).write(vals)
        
        # 3. Run grouping logic
        if not self._context.get('skip_grouping'):
            self.env.flush_all() 
            self.invalidate_recordset(['invoice_line_ids', 'line_ids'])
            for move in self.with_context(skip_grouping=True):
                if move.state == 'draft' and move.move_type in ['out_invoice', 'out_refund']:
                    move.action_group_lines()
                    move.action_group_lines_by_template()
        return True # Since we handled the writes inside the loop
    

    def _clean_empty_product_lines(self, commands):
        new_commands = []
        for command in commands:
            # command structure: (0, 0, {values}) or (1, id, {values})
            if isinstance(command, (list, tuple)) and len(command) == 3 and isinstance(command[2], dict):
                v = command[2]
                display_type = v.get('display_type', 'product') 
                product_id = v.get('product_id')

                # Identify and drop lines where product_id is null/missing
                if display_type not in ['line_section', 'line_note'] and not product_id:
                    if command[0] == 1:
                        existing_line = self.env['account.move.line'].browse(command[1])
                        if not existing_line.product_id:
                            continue
                    else:
                        continue 
            
            new_commands.append(command)
        return new_commands

    def action_set_to_review(self):
        for record in self:
            # Update the 'review' field to True and set the 'state' to 'review'
            record.write({
                'state': 'review',
            })
    
    def action_set_to_unreview(self):
        for record in self:
            record.write({
                'state': 'draft',
            })

    def _assign_picking_type(self):
        """Helper method to determine and assign the picking type based on warehouse and move type."""
        for move in self:
            
            if move.picking_type_id:
                continue 

            if not move.warehouse_id:
                move.picking_type_id = False
                continue  # Use continue instead of return to handle batched records

            picking_type = False

            if move.move_type == 'out_invoice':    # Customer Invoice
                picking_type = move.warehouse_id.out_type_id
            elif move.move_type == 'in_invoice':  # Vendor Bill
                picking_type = move.warehouse_id.in_type_id
            elif move.move_type == 'out_refund':  # Customer Credit Note
                picking_type = move.warehouse_id.return_type_id
            elif move.move_type == 'in_refund':   # Vendor Credit Note
                picking_type = move.warehouse_id.out_type_id

            move.picking_type_id = picking_type.id if picking_type else False
   
    def action_post(self):
        """
        1. Check available quantities.
        2. If it's a first-time post for Customer Invoices/Refunds, update date to today.
        3. Update partner to 'vendor' if it's a vendor bill.
        """
        self._assign_picking_type()

        # 1. Logic for quantity checks
        self._check_available_quantities()
        
        # 2. Update date for first-time Customer Invoices/Refunds
        today = fields.Date.context_today(self)
        for move in self:
            is_customer_move = move.move_type in ('out_invoice', 'out_refund')
            if is_customer_move and not move.posted_before:
                move.write({'invoice_date': today})

        # 3. Call super to perform the actual posting
        res = super(AccountMove, self).action_post()
        
        # --- START NEW CUSTOMER INVOICE UPDATE LOGIC ---
        for move in self:
            if move.move_type in ('out_invoice') and move.invoice_date:
                products = move.invoice_line_ids.filtered(lambda l: l.product_id).mapped('product_id')
                for product in products:
                    # Only update if the field is empty, or the current invoice date is newer
                    if not product.last_invoiced or move.invoice_date > product.last_invoiced:
                        product.sudo().write({'last_invoiced': move.invoice_date})
        # --- END NEW CUSTOMER INVOICE UPDATE LOGIC ---

        # 4. Existing logic for Vendor updates + NEW Purchase Price Logic
        for move in self:
            if move.move_type in ('in_invoice', 'in_refund') and move.partner_id:
                if not move.partner_id.is_vendor:
                    move.partner_id.sudo().write({'is_vendor': True})
                
                if move.move_type == 'in_invoice':
                    # --- START NEW PURCHASE PRICE UPDATE LOGIC ---
                    template_prices = {}
                    for line in move.invoice_line_ids.filtered(lambda l: l.product_id):
                        tmpl = line.product_id.product_tmpl_id
                        template_prices.setdefault(tmpl, []).append(line.price_unit)
                    
                    for tmpl, prices in template_prices.items():
                        avg_price = sum(prices) / len(prices)
                        tmpl.last_purchase_price = avg_price
                    # --- END NEW PURCHASE PRICE UPDATE LOGIC ---
                    
        return res

    def action_post_2(self):
        # First, check available quantities for all moves
        self._check_available_quantities()

        today = fields.Date.context_today(self)
        for move in self:
            is_customer_move = move.move_type in ('out_invoice', 'out_refund')
            if is_customer_move and not move.posted_before:
                move.write({'invoice_date': today})

        moves_with_payments = self.filtered('payment_id')
        other_moves = self - moves_with_payments
        
        # Post moves with payments
        if moves_with_payments:
            moves_with_payments.payment_id.action_post()
        
        # Post other moves
        if other_moves:
            other_moves._post(soft=False)
            
        # --- START NEW CUSTOMER INVOICE UPDATE LOGIC ---
        for move in self:
            if move.move_type in ('out_invoice') and move.invoice_date:
                products = move.invoice_line_ids.filtered(lambda l: l.product_id).mapped('product_id')
                for product in products:
                    # Only update if the field is empty, or the current invoice date is newer
                    if not product.last_invoiced or move.invoice_date > product.last_invoiced:
                        product.sudo().write({'last_invoiced': move.invoice_date})
        # --- END NEW CUSTOMER INVOICE UPDATE LOGIC ---
            
        # --- START NEW PURCHASE PRICE UPDATE LOGIC ---
        for move in self:
            if move.move_type == 'in_invoice':
                template_prices = {}
                for line in move.invoice_line_ids.filtered(lambda l: l.product_id):
                    tmpl = line.product_id.product_tmpl_id
                    template_prices.setdefault(tmpl, []).append(line.price_unit)
                
                for tmpl, prices in template_prices.items():
                    avg_price = sum(prices) / len(prices)
                    tmpl.last_purchase_price = avg_price
        # --- END NEW PURCHASE PRICE UPDATE LOGIC ---
        

        return False

    def update_acc_move_lines(self):
        """
        Push manual price/discount changes from the Product Variant-grouped view 
        back to the actual account.move.line records.
        """
        for move in self:
            # Optional: Strict check for draft state
            # if move.state != 'draft':
            #     raise UserError(_("You can only update lines for draft invoices."))

            if not move.grouped_line_ids:
                continue

            for grouped_line in move.grouped_line_ids:
                if not grouped_line.product_id:
                    continue

                # 1st Change: Filter out lines where both mirror fields are zero
                if float_is_zero(grouped_line.bprice_mirror, precision_digits=2) and \
                   float_is_zero(grouped_line.product_discount_mirror, precision_digits=2):
                    continue

                # Search for related account.move.line records matching this variant
                related_lines = self.env['account.move.line'].search([
                    ('move_id', '=', move.id),
                    ('product_id', '=', grouped_line.product_id.id),
                ])

                if not related_lines:
                    continue

                # Update all related variant lines at once for better performance
                related_lines.write({
                    'price_unit': grouped_line.bprice_mirror,
                    'discount': grouped_line.product_discount_mirror,
                })

                # 2nd Change: Reset the mirror field values to zero after applying
                grouped_line.write({
                    'bprice_mirror': 0.0,
                    'product_discount_mirror': 0.0,
                })
            
            # 3rd Change: Trigger variant re-grouping execution at the end of the move loop
            move.action_group_lines()
        
        return True


    def update_acc_move_lines_pt(self):
        """
        Push manual price/discount changes from the Template-grouped view 
        back to the actual account.move.line records.
        """
        for move in self:
            # Optional: Strict check for draft state
            # if move.state != 'draft':
            #     raise UserError(_("You can only update lines for draft invoices."))

            if not move.grouped_line_ids_pt:
                continue

            for grouped_line in move.grouped_line_ids_pt:
                if not grouped_line.product_template_id:
                    continue

                # 1st Change: Filter grouped lines only where one of the mirror fields is not zero
                if float_is_zero(grouped_line.bprice_mirror, precision_digits=2) and \
                float_is_zero(grouped_line.product_discount_mirror, precision_digits=2):
                    continue

                # Search for all move lines that belong to this product template
                related_lines = self.env['account.move.line'].search([
                    ('move_id', '=', move.id),
                    ('product_id.product_tmpl_id', '=', grouped_line.product_template_id.id),
                ])

                if not related_lines:
                    continue

                # Update all related lines at once
                related_lines.write({
                    'price_unit': grouped_line.bprice_mirror,
                    'discount': grouped_line.product_discount_mirror,
                })

                # 2nd Change: Reset the mirror field values of the filtered lines to zero
                grouped_line.write({
                    'bprice_mirror': 0.0,
                    'product_discount_mirror': 0.0,
                })
            
            move.action_group_lines_by_template()
        
        return True

    def button_draft_and_update(self):  
        """  
        Runs button_draft() and then calls update_acc_move_lines()  
        """  
        # Call the original button_draft method  
        self.button_draft() 

        # Check if the move_type is 'out_invoice' (Customer Invoice)
        if self.move_type == 'out_invoice':
            self.update_acc_move_lines_price()
        

    def update_acc_move_lines_price(self):
        """
        Updates price_unit and discount in account.move.line 
        based on lst_price and product_discount from product.product.
        """
        for move in self:
            for line in move.invoice_line_ids:
                if line.product_id:
                    # Fetch lst_price and product_discount from product.product
                    new_price_unit = line.product_id.lst_price
                    new_discount = line.product_id.product_discount

                    # Update the move line with new values
                    line.write({
                        'price_unit': new_price_unit,
                        'discount': new_discount
                    })

    def action_return_or_credit_note(self):
        self.ensure_one()

        # 1. Fetch the deadline from settings
        # (Assuming you named the field 'cn_deadline_days' in res.config.settings)
        icp = self.env['ir.config_parameter'].sudo()
        deadline_days = int(icp.get_param('acc_enhance.cn_deadline_days', default=0))

        # 2. Check the date difference if a deadline is set
        if deadline_days > 0:
            invoice_date = self.invoice_date or fields.Date.context_today(self)
            today = fields.Date.context_today(self)
            diff = (today - invoice_date).days

            if diff > deadline_days:
                # 3. Check for the Bypass Group
                if not self.env.user.has_group('acc_enhance.group_bypass_cn_deadline'):
                    raise UserError(_(
                        "Returns or Credit Notes cannot be made after %s days. "
                        "This invoice is %s days old. Please contact an authorized supervisor."
                    ) % (deadline_days, diff))

        # --- Original Logic Starts Here ---
        delivery = self.env['stock.picking'].search([
            ('origin', '=', self.name),
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', '=', 'done')
        ], limit=1)

        # FIX: If not found by invoice name, check by the source Sales Order origin
        if not delivery and self.invoice_origin:
            delivery = self.env['stock.picking'].search([
                ('origin', '=', self.invoice_origin),
                ('picking_type_id.code', '=', 'outgoing'),
                ('state', '=', 'done')
            ], limit=1)

        if delivery:
            # 2. CHECK FOR EXISTING READY RETURN
            # We look for a picking where the 'location_id' is the original 'location_dest_id'
            # and the origin mentions the original delivery name.
            existing_return = self.env['stock.picking'].search([
                ('picking_type_id.code', '=', 'incoming'),
                ('cn_id', '=', False),  # Check if Credit Note field is empty
                ('origin_cn', '=', True),  # Check if Credit Note field is empty
                ('state', 'not in', ['cancel']), # Usually you want an active picking
                ('origin', 'ilike', delivery.name) # Origin usually contains original picking name
            ], limit=1)

            if existing_return:
                # Open the existing Ready picking instead of the wizard
                return {
                    'name': 'Existing Return Picking',
                    'type': 'ir.actions.act_window',
                    'res_model': 'stock.picking',
                    'res_id': existing_return.id,
                    'view_mode': 'form',
                    'target': 'current', # Opens in the main window
                }

            # 3. If no existing ready return, open the standard wizard
            return {
                'name': 'Return Picking',
                'type': 'ir.actions.act_window',
                'res_model': 'stock.return.picking',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'active_id': delivery.id,
                    'active_ids': [delivery.id],
                    'active_model': 'stock.picking',
                    'return_from_credit_note': True,
                    'default_is_credit_note_lock': True,
                    'source_invoice_id': self.id,
                },
            }
    
        # 4. Fallback for Reverse Invoice
        else:
            return {
                'name': 'Reverse Invoice',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move.reversal',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_move_ids': [self.id],
                    'active_model': 'account.move',
                    'active_ids': [self.id],
                },
            }
        
    def action_return_or_credit_note_old(self):
        self.ensure_one()
        
        # 1. Find the original delivery
        delivery = self.env['stock.picking'].search([
            ('origin', '=', self.name),
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', '=', 'done')
        ], limit=1)

        if delivery:
            # 2. CHECK FOR EXISTING READY RETURN
            # We look for a picking where the 'location_id' is the original 'location_dest_id'
            # and the origin mentions the original delivery name.
            existing_return = self.env['stock.picking'].search([
                ('picking_type_id.code', '=', 'incoming'),
                ('cn_id', '=', False),  # Check if Credit Note field is empty
                ('origin_cn', '=', True),  # Check if Credit Note field is empty
                ('state', 'not in', ['cancel']), # Usually you want an active picking
                ('origin', 'ilike', delivery.name) # Origin usually contains original picking name
            ], limit=1)

            if existing_return:
                # Open the existing Ready picking instead of the wizard
                return {
                    'name': 'Existing Return Picking',
                    'type': 'ir.actions.act_window',
                    'res_model': 'stock.picking',
                    'res_id': existing_return.id,
                    'view_mode': 'form',
                    'target': 'current', # Opens in the main window
                }

            # 3. If no existing ready return, open the standard wizard
            return {
                'name': 'Return Picking',
                'type': 'ir.actions.act_window',
                'res_model': 'stock.return.picking',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'active_id': delivery.id,
                    'active_ids': [delivery.id],
                    'active_model': 'stock.picking',
                    'return_from_credit_note': True,
                    'default_is_credit_note_lock': True,
                    'source_invoice_id': self.id,
                },
            }
    
        # 4. Fallback for Reverse Invoice
        else:
            return {
                'name': 'Reverse Invoice',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move.reversal',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_move_ids': [self.id],
                    'active_model': 'account.move',
                    'active_ids': [self.id],
                },
            }

    @api.depends('name')
    def _compute_credit_note_count(self):
        for move in self:
            if move.move_type != 'out_invoice' or not move.name:
                move.credit_note_count = 0
                continue

            # Count credit notes where invoice_origin matches this invoice's name
            count = self.env['account.move'].search_count([
                ('move_type', '=', 'out_refund'),
                ('invoice_origin', '=', move.name),
                ('state', '!=', 'cancel')
            ])
            move.credit_note_count = count

    def _check_available_quantities(self):
        for move in self:
            if move.move_type != 'out_invoice':
                continue

            if move.sale_order_count != 0:
                continue

            source_location = move.picking_type_id.default_location_src_id
            if not source_location:
                raise UserError(_("No source location is defined for this operation."))

            seen_lines = {}
            for line in move.invoice_line_ids:
                product = line.product_id
                if not product:
                    continue

                # Check if the product is a BOM Kit (Phantom BOM)
                kit_bom = self.env['mrp.bom'].search([
                    ('type', '=', 'phantom'),
                    '|',
                    ('product_id', '=', product.id),
                    '&', ('product_id', '=', False), ('product_tmpl_id', '=', product.product_tmpl_id.id)
                ], limit=1)
                is_kit = bool(kit_bom)

                # Skip line validation if it is NEITHER a storable product NOR a Kit
                if product.detailed_type != 'product' and not is_kit:
                    continue

                # Kits ignore lots; standard products look up lot records
                lot = None
                if line.barcode_lookup and not is_kit:
                    lot = self.env['stock.lot'].search([
                        ('name', '=', line.barcode_lookup),
                        ('product_id', '=', product.id)
                    ], limit=1)

                key = (product.id, lot.id if lot else None)

                if key in seen_lines:
                    seen_lines[key] += line.quantity
                else:
                    seen_lines[key] = line.quantity

                uom_rounding = product.uom_id.rounding
                quantity_on_hand = 0

                # --- STOCK CALCULATION ROUTE ---
                if is_kit:
                    # 1. Explode the kit down to its core components using a base qty of 1
                    try:
                        # explode() returns (bom, bom_lines)
                        bom, bom_lines = kit_bom.explode(product, 1.0)
                        
                        kit_possibilities = []
                        for bom_line, bom_line_data in bom_lines:
                            component = bom_line.product_id
                            
                            # Only check stock for storable components
                            if component.detailed_type != 'product':
                                continue
                            
                            # Calculate how many units of this component make up exactly 1 Kit
                            qty_per_kit = bom_line_data['qty']
                            
                            # Find the physical unreserved stock of this component at this exact location
                            component_qty = self.env['stock.quant']._get_available_quantity(
                                component, location_id=source_location
                            )
                            
                            # Floor division shows how many total kits this component can sustain
                            kit_possibilities.append(component_qty // qty_per_kit)
                        
                        # Your total kits on hand matches your weakest/lowest component link
                        quantity_on_hand = min(kit_possibilities) if kit_possibilities else 0.0
                    except Exception:
                        quantity_on_hand = 0.0
                else:
                    # Standard product logic
                    if lot:
                        if product.tracking != 'none':
                            quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                                product, location_id=source_location, lot_id=lot
                            )
                        else:
                            quants = self.env['stock.quant'].search([
                                ('product_id', '=', product.id),
                                ('location_id', '=', source_location.id),
                                ('lot_id', '=', lot.id)
                            ])
                            quantity_on_hand = sum(quants.mapped('quantity'))
                    else:
                        quantity_on_hand = self.env['stock.quant']._get_available_quantity(
                            product, location_id=source_location
                        )

                quantity_on_hand = float_round(quantity_on_hand, precision_rounding=uom_rounding)

                if seen_lines[key] > quantity_on_hand:
                    lot_msg = f" (Lot/Serial: {lot.name})" if lot else ""
                    warehouse = move.picking_type_id.warehouse_id
                    
                    raise UserError(_(
                        "Not enough stock for product %(product)s%(lot)s.\n"
                        "Warehouse: %(warehouse)s\n"
                        "Location: %(location)s\n"
                        "Available: %(available).2f, Requested: %(requested).2f",
                        product=product.display_name,
                        lot=lot_msg,
                        warehouse=warehouse.display_name if warehouse else 'N/A',
                        location=source_location.display_name,
                        available=quantity_on_hand,
                        requested=seen_lines[key]
                    ))

    def button_draft_2(self):
        for move in self:
            picking = move.invoice_picking_id

            # Case 3: No associated transfer → default behavior
            if not picking:
                move.picking_count = 0
                move.invoice_picking_id = False
                continue

            # Case 1: Transfer exists but not validated
            if picking.state not in ('done', 'cancel'):
                # Delete the picking (also deletes stock moves & lines)
                picking.unlink()
                # Reset counters & clear picking link
                move.picking_count = 0
                move.invoice_picking_id = False
                continue

            # Case 2: Transfer exists and validated
            if picking.state == 'done':
                raise UserError(
                    "This invoice has a validated transfer. "
                    "Resetting to draft is not allowed. Please create a credit note instead."
                )

        # Call your normal draft + update process
        return self.button_draft_and_update()

    @api.onchange('pricelist_id')
    def _onchange_pricelist_update_lines(self):
        """Update invoice line prices and (when appropriate) discounts when the pricelist changes in the UI."""
        if not self or not self.pricelist_id or self.move_type not in ('out_invoice'):

            for line in self.invoice_line_ids:
                line.price_unit = line.product_id.lst_price
                line.discount = line.product_id.product_discount
            return

        for line in self.invoice_line_ids:

            if line.is_not_in_pricelist():
                line.price_unit = line.product_id.lst_price
                line.discount = line.product_id.product_discount
                continue

            if not line.product_id:
                continue

            # 1) compute the price the pricelist returns (final price)
            final_price = self.pricelist_id._get_product_price(
                product=line.product_id,
                quantity=line.quantity or 1.0,
                uom=line.product_uom_id,
                date=self.invoice_date or fields.Date.context_today(self),
                partner=self.partner_id,
            ) or 0.0

            base_price = line.product_id.with_context(
                    uom=line.product_uom_id.id,
                    partner_id=self.partner_id.id,
                    date=self.invoice_date or fields.Date.context_today(self),
                ).lst_price or 0.0

            # 2) behave depending on discount_policy:
            #    - 'with_discount'  -> price already includes discount (show only final price)
            #    - 'without_discount' -> show base price and a discount percent
            if self.pricelist_id.discount_policy == 'without_discount':
                # compute the public/base price in the correct uom (lst_price respects uom via context)
                
                if base_price and base_price != 0.0:
                    # discount percent = (base - final) / base * 100
                    discount_pct = (base_price - final_price) / base_price * 100.0
                    # round & clamp to sane bounds
                    discount_pct = float_round(discount_pct, precision_digits=2)
                    discount_pct = max(min(discount_pct, 100.0), -100.0)
                    line.price_unit = base_price
                    line.discount = discount_pct
            
            else:
                # discount included in price: write final price and clear discounts
                line.price_unit = final_price
                line.discount = 0.0

    is_lock_group_user = fields.Boolean(
        string="Is Lock Group User",
        compute="_compute_is_lock_group_user",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_is_lock_group_user(self):
        for move in self:
            move.is_lock_group_user = self.env.user.has_group("acc_enhance.group_lock_invoice_price")
    
    increase_price = fields.Boolean(
        string="Increase Price?",
        compute="_compute_increase_price",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_increase_price(self):
        for move in self:
            move.increase_price = self.env.user.has_group("acc_enhance.group_invoice_price_user")

    is_billing = fields.Boolean(
        string="Is Billing?",
        compute="_compute_is_billing",
        store=False  # not stored, recalculated every time
    )

    @api.depends()
    def _compute_is_billing(self):
        for move in self:
            # True if user is NOT an account manager
            move.is_billing = not self.env.user.has_group("account.group_account_manager")

    def js_remove_outstanding_partial(self, partial_id):
        """
        Called by the payment widget to remove a reconciled entry on this invoice.
        Block the action when the move is a supplier/customer invoice or refund
        AND the move has is_billing = True.
        """
        # ensure one because the original method uses self.ensure_one()
        self.ensure_one()

        # Check move type and is_billing flag
        if self.is_billing :
            _logger.info(
                "Blocking js_remove_outstanding_partial on move %s (type=%s, is_billing=%s)",
                self.id, self.move_type, self.is_billing
            )
            raise exceptions.UserError(
                _("Not authorized to unreconcile payments for billing invoices/refunds.")
            )

        # Otherwise delegate to original implementation
        return super(AccountMove, self).js_remove_outstanding_partial(partial_id)
    

    def action_team_invoices(self):
        """Return dynamic action showing invoices based on user's allowed teams unless they have full access"""
        allow_all_xmlid = "sales_employees.group_allow_salesteams"

        if not self.env.user.has_group(allow_all_xmlid):
            # Restrict to only the user's sales teams
            allowed_teams = self.env.user.crm_team_ids.ids
            if allowed_teams:
                domain = [
                    ("move_type", "=", "out_invoice"),
                    ("team_id", "in", allowed_teams),
                ]
            else:
                # No teams assigned → block access by returning empty domain
                domain = [("id", "=", 0)]
        else:
            # Full access → show all customer invoices
            domain = [("move_type", "=", "out_invoice")]

        action = {
            'type': 'ir.actions.act_window',
            'name': _('My Team Invoices'),
            'res_model': 'account.move',
            'view_mode': 'tree,kanban,form',
            'views': [
                (self.env.ref('account.view_out_invoice_tree').id, 'tree'),
                (False, 'kanban'),
                (self.env.ref('account.view_move_form').id, 'form'),
            ],
            'search_view_id': self.env.ref('account.view_account_invoice_filter').id,
            'domain': domain,
            'context': {'default_move_type': 'out_invoice'},
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    Create a customer invoice
                </p>
                <p>
                    Create invoices, register payments and keep track of the discussions with your customers.
                </p>
            """,
        }
        return action

    def action_team_credit_notes(self):
        """Return dynamic action showing credit notes based on user's allowed teams unless they have full access"""
        allow_all_xmlid = "sales_employees.group_allow_salesteams"

        if not self.env.user.has_group(allow_all_xmlid):
            # Restrict to only the user's sales teams
            allowed_teams = self.env.user.crm_team_ids.ids
            if allowed_teams:
                domain = [
                    ("move_type", "=", "out_refund"),
                    ("team_id", "in", allowed_teams),
                ]
            else:
                # No teams assigned → block access by returning empty domain
                domain = [("id", "=", 0)]
        else:
            # Full access → show all credit notes
            domain = [("move_type", "=", "out_refund")]

        action = {
            'type': 'ir.actions.act_window',
            'name': _('Credit Notes (My Teams)'),
            'res_model': 'account.move',
            'view_mode': 'tree,kanban,form',
            'views': [
                (self.env.ref('account.view_out_credit_note_tree').id, 'tree'),
                (False, 'kanban'),
                (self.env.ref('account.view_move_form').id, 'form'),
            ],
            'search_view_id': self.env.ref('account.view_account_invoice_filter').id,
            'domain': domain,
            'context': {'default_move_type': 'out_refund'},
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    Create a credit note
                </p>
                <p>
                    Use credit notes to refund customers or adjust incorrect invoices.
                </p>
            """,
        }
        return action

    def action_team_vendor_bills(self):
        """Return dynamic action showing vendor bills based on user's allowed teams unless they have full access"""
        allow_all_xmlid = "sales_employees.group_allow_salesteams"

        if not self.env.user.has_group(allow_all_xmlid):
            # Restrict to only the user's sales teams
            allowed_teams = self.env.user.crm_team_ids.ids
            if allowed_teams:
                domain = [
                    ("move_type", "=", "in_invoice"),
                    ("team_id", "in", allowed_teams),
                ]
            else:
                # No teams assigned → block access by returning empty domain
                domain = [("id", "=", 0)]
        else:
            # Full access → show all vendor bills
            domain = [("move_type", "=", "in_invoice")]

        action = {
            'type': 'ir.actions.act_window',
            'name': _("Vendor Bills (My Teams)"),
            'res_model': 'account.move',
            'view_mode': 'tree,kanban,form',
            'views': [
                (self.env.ref('account.view_in_invoice_tree').id, 'tree'),
                (False, 'kanban'),
                (self.env.ref('account.view_move_form').id, 'form'),
            ],
            'search_view_id': self.env.ref('account.view_account_invoice_filter').id,
            'domain': domain,
            'context': {'default_move_type': 'in_invoice'},
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    Create a vendor bill
                </p>
                <p>
                    Record vendor bills and manage payments efficiently.
                </p>
            """,
        }
        return action
    

    def action_team_vendor_refunds(self):
        """Return dynamic action showing vendor refunds based on user's allowed teams unless they have full access"""
        allow_all_xmlid = "sales_employees.group_allow_salesteams"

        if not self.env.user.has_group(allow_all_xmlid):
            # Restrict to only the user's sales teams
            allowed_teams = self.env.user.crm_team_ids.ids
            if allowed_teams:
                domain = [
                    ("move_type", "=", "in_refund"),
                    ("team_id", "in", allowed_teams),
                ]
            else:
                # No teams assigned → block access by returning empty domain
                domain = [("id", "=", 0)]
        else:
            # Full access → show all vendor refunds
            domain = [("move_type", "=", "in_refund")]

        action = {
            'type': 'ir.actions.act_window',
            'name': _("Vendor Credit Notes (My Teams)"),
            'res_model': 'account.move',
            'view_mode': 'tree,kanban,form',
            'views': [
                (self.env.ref('account.view_in_invoice_tree').id, 'tree'),
                (False, 'kanban'),
                (self.env.ref('account.view_move_form').id, 'form'),
            ],
            'search_view_id': self.env.ref('account.view_account_invoice_filter').id,
            'domain': domain,
            'context': {'default_move_type': 'in_refund'},
            'help': """
                <p class="o_view_nocontent_smiling_face">
                    Record a vendor refund
                </p>
                <p>
                    Manage refunds from your suppliers and track credit notes efficiently.
                </p>
            """,
        }
        return action

    def open_whatsapp(self):
        for record in self:
            if record.partner_id.mobile:
                url = f"https://wa.me/+2{record.partner_id.mobile}?text=Hello%20{record.partner_id.name},%20"
                return {
                    'type': 'ir.actions.act_url',
                    'url': url,
                    'target': 'new',
                }
    
    def copy(self, default=None):
        # Prevent duplication for Customer Invoices and Credit Notes
        if self.move_type in ['out_invoice', 'out_refund']:
            # Check if the user DOES NOT have the Advisor group
            if not self.env.user.has_group('account.group_account_manager'):
                raise UserError(_(
                    "Duplicating Customer Invoices or Credit Notes is strictly prohibited "
                    "for your user level. Please create a new record."
                ))
        return super(AccountMove, self).copy(default)
    
    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        # 1. Get the standard view generated by Odoo
        res = super().get_view(view_id=view_id, view_type=view_type, **options)
        
        # 2. Check the Context to see if we are dealing with Customer Credit Notes
        if self.env.context.get('default_move_type') == 'out_refund':
            
            # Apply to both List (tree) and Record (form) views
            if view_type in ['tree','form']:
                doc = etree.XML(res['arch'])
                
                # 3. Logic for 'Create' Button
                if  self.env.user.has_group('acc_enhance.group_allow_credit_notes'):
                    doc.set('create', '1')
                    doc.set('edit', '1')
                    doc.set('delete', '1')

                else:
                    doc.set('create', '0')
                    doc.set('edit', '0')
                    doc.set('delete', '0')
                    
                # 5. Save the modified XML back to the view
                res['arch'] = etree.tostring(doc, encoding='unicode')
                
        return res

    partner_ledger_balance = fields.Monetary(
        string='Partner Balance',
        compute='_compute_partner_ledger_balance',
        store=True, 
        help='Calculates the current posted ledger balance.'
    )

    @api.depends('partner_id', 'company_id')
    def _compute_partner_ledger_balance(self):
        for move in self:
            # Extract the real database ID to prevent silent failures in the UI onchange environment (NewId)
            partner_id = move.partner_id._origin.id or move.partner_id.id
            company_id = move.company_id._origin.id or move.company_id.id or self.env.company.id

            if partner_id:
                domain = [
                    ('partner_id', '=', partner_id),
                    ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable']),
                    ('parent_state', '=', 'posted'),
                    ('company_id', '=', company_id)
                ]
                
                result = self.env['account.move.line'].read_group(
                    domain,
                    ['balance:sum'],
                    []
                )
                
                move.partner_ledger_balance = result[0]['balance'] if result else 0.0
            else:
                move.partner_ledger_balance = 0.0