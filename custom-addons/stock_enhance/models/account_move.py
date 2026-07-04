from odoo import models, api, fields, _
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_round

class AccountMove(models.Model):
    _inherit = 'account.move'

    selling_mode = fields.Selection(
        selection=[
            ('retail', 'Retail'),
            ('wholesale', 'Wholesale')
        ],
        string='Selling Mode',
    )

    @api.model
    def default_get(self, fields_list):
        """Compute conditional default for selling_mode."""
        defaults = super().default_get(fields_list)
        move_type = self._context.get('default_move_type')

        if move_type in ['out_invoice', 'out_refund', 'in_invoice', 'in_refund']:
            # ✅ Use system parameter default for invoices and refunds
            defaults['selling_mode'] = (
                self.env['ir.config_parameter']
                .sudo()
                .get_param('account_move.default_selling_mode', default='retail')
            )
        else:
            # ✅ Default to retail for other move types
            defaults['selling_mode'] = 'retail'

        return defaults
   
class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    default_selling_mode = fields.Selection(
        selection=[
            ('retail', 'Retail'),
            ('wholesale', 'Wholesale')
        ],
        string='Default Selling Mode',
        default='retail',
        help="Set the default selling mode for invoices.",
        required=True,
        default_model='account.move',  # Replace with the actual model where this field applies
        config_parameter='account_move.default_selling_mode'
    )

    def set_values(self):
        
    #    Set the default selling mode in the configuration parameters.
        
        super(ResConfigSettings, self).set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'account_move.default_selling_mode', self.default_selling_mode
        )

    @api.model
    def get_values(self):
        
    #    Retrieve the default selling mode from the configuration parameters.
        
        res = super(ResConfigSettings, self).get_values()
        res['default_selling_mode'] = self.env['ir.config_parameter'].sudo().get_param(
            'account_move.default_selling_mode', default='retail'
        )
        return res
    
    
class InvoiceStockMove(models.Model):
    _inherit = 'account.move'

    def action_stock_move(self):
        if not self.picking_type_id:
            raise UserError(_("Please select a picking type"))
        
        for order in self:
            if not order.invoice_picking_id:
                pick = {}
                if order.picking_type_id.code == 'outgoing' and order.move_type != 'in_refund':
                    pick = {
                        'picking_type_id': order.picking_type_id.id,
                        'partner_id': order.partner_id.id,
                        'origin': order.name,
                        'invoice_id': order.id,
                        'location_dest_id': order.partner_id.property_stock_customer.id,
                        'location_id': order.picking_type_id.default_location_src_id.id,
                        'move_type': 'direct'
                    }
                elif order.picking_type_id.code == 'outgoing' and order.move_type == 'in_refund':
                    pick = {
                        'picking_type_id': order.picking_type_id.id,
                        'partner_id': order.partner_id.id,
                        'origin': order.name,
                        'invoice_id': order.id,
                        'location_dest_id': order.env.ref('stock.stock_location_suppliers').id,
                        'location_id': order.picking_type_id.default_location_src_id.id,
                        'move_type': 'direct',
                        'from_rbill': True,
                    }
                elif order.picking_type_id.code == 'incoming' and order.move_type == 'out_refund':
                    pick = {
                        'picking_type_id': order.picking_type_id.id,
                        'partner_id': order.partner_id.id,
                        'origin': order.name,
                        'invoice_id': order.id,
                        'location_dest_id': order.picking_type_id.default_location_dest_id.id,
                        'location_id': order.partner_id.property_stock_supplier.id,
                        'move_type': 'direct',
                        'is_return_from_credit_note': True,
                    }
                elif order.picking_type_id.code == 'incoming' and order.move_type != 'out_refund':
                    pick = {
                        'picking_type_id': order.picking_type_id.id,
                        'partner_id': order.partner_id.id,
                        'origin': order.name,
                        'invoice_id': order.id,
                        'location_dest_id': order.picking_type_id.default_location_dest_id.id,
                        'location_id': order.partner_id.property_stock_supplier.id,
                        'move_type': 'direct'
                    }
                    
                picking = self.env['stock.picking'].create(pick)
                order.write({'invoice_picking_id': picking.id, 'picking_count': 1})
            else:
                picking = order.invoice_picking_id

            existing_moves = self.env['stock.move'].search([('picking_id', '=', picking.id)])
            if not existing_moves:
                move_data = []
                for line in order.invoice_line_ids.filtered(lambda r: r.product_id.type in ['product', 'consu']):
                    bom = self.env['mrp.bom'].search([
                        ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                        ('type', '=', 'phantom')
                    ], limit=1)
                    
                    if bom:
                        # EXPLOSION FIX: bom.explode returns (mrp.bom.line, line_data) tuples
                        dummy, components = bom.explode(line.product_id, line.quantity)
                        for bom_line, b_line_data in components:
                            move_data.append({
                                'line': line, 
                                'product': bom_line.product_id,       # Extract the actual product
                                'qty': b_line_data['qty'], 
                                'uom_id': bom_line.product_uom_id.id  # Use the component's UoM
                            })
                    else:
                        move_data.append({
                            'line': line, 
                            'product': line.product_id, 
                            'qty': line.quantity, 
                            'uom_id': line.product_uom_id.id
                        })
                
                moves = self._create_stock_moves_from_data(picking, move_data)
                
                if order.move_type == 'out_invoice':
                    move_ids = moves._action_confirm_en()
                else:
                    move_ids = moves._action_confirm()
                move_ids._action_assign()

    def _create_stock_moves_from_data(self, picking, move_data):
        moves = self.env['stock.move']
        for data in move_data:
            line = data['line']
            template = {
                'name': line.name or data['product'].name,
                'product_id': data['product'].id,
                'product_uom': data['uom_id'],
                'product_uom_qty': data['qty'],
                'location_id': picking.location_id.id,
                'location_dest_id': picking.location_dest_id.id,
                'picking_id': picking.id,
                'state': 'draft',
                'company_id': line.move_id.company_id.id,
                'price_unit': line.price_unit if data['product'] == line.product_id else 0.0,
                'picking_type_id': picking.picking_type_id.id,
                'warehouse_id': picking.picking_type_id.warehouse_id.id,
            }
            moves += self.env['stock.move'].create(template)
        return moves
    
    def action_stock_move_old(self):
        if not self.picking_type_id:
            raise UserError(_(
                " Please select a picking type"))
        for order in self:
            if not self.invoice_picking_id:
                pick = {}
                if self.picking_type_id.code == 'outgoing' and self.move_type != 'in_refund':
                    pick = {
                        'picking_type_id': self.picking_type_id.id,
                        'partner_id': self.partner_id.id,
                        'origin': self.name,
                        'invoice_id': self.id,
                        'location_dest_id': self.partner_id.property_stock_customer.id,
                        'location_id': self.picking_type_id.default_location_src_id.id,
                        'move_type': 'direct'
                    }

                if self.picking_type_id.code == 'outgoing' and self.move_type == 'in_refund':
                    pick = {
                        'picking_type_id': self.picking_type_id.id,
                        'partner_id': self.partner_id.id,
                        'origin': self.name,
                        'invoice_id': self.id,
                        'location_dest_id': self.env.ref('stock.stock_location_suppliers').id,
                        'location_id': self.picking_type_id.default_location_src_id.id,
                        'move_type': 'direct',
                        'from_rbill': True,
                    }
                
                if self.picking_type_id.code == 'incoming' and self.move_type == 'out_refund':
                    pick = {
                        'picking_type_id': self.picking_type_id.id,
                        'partner_id': self.partner_id.id,
                        'origin': self.name,
                        'invoice_id': self.id,
                        'location_dest_id': self.picking_type_id.default_location_dest_id.id,
                        'location_id': self.partner_id.property_stock_supplier.id,
                        'move_type': 'direct',
                        'is_return_from_credit_note': True,
                    }

                if self.picking_type_id.code == 'incoming' and self.move_type != 'out_refund':
                    pick = {
                        'picking_type_id': self.picking_type_id.id,
                        'partner_id': self.partner_id.id,
                        'origin': self.name,
                        'invoice_id': self.id,
                        'location_dest_id': self.picking_type_id.default_location_dest_id.id,
                        'location_id': self.partner_id.property_stock_supplier.id,
                        'move_type': 'direct'
                    }
                picking = self.env['stock.picking'].create(pick)
                self.invoice_picking_id = picking.id
                self.picking_count = len(picking)
                moves = order.invoice_line_ids.filtered(
                    lambda r: r.product_id.type in ['product', 'consu'])._create_stock_moves(picking)
                
                if self.move_type == 'out_invoice':  # Customer Invoice
                    move_ids = moves._action_confirm_en()
                else:  # Other types (e.g., Vendor Bills, Credit Notes)
                    move_ids = moves._action_confirm()

                move_ids._action_assign()
   
