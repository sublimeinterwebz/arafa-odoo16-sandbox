from odoo import models, api, fields, _
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_round

class AccountMove(models.Model):
    _inherit = 'account.move'

    """
    selling_mode = fields.Selection(
        selection=[
            ('retail', 'Retail'),
            ('wholesale', 'Wholesale')
        ],
        string='Selling Mode',
        default=lambda self: self.env['ir.config_parameter'].sudo().get_param('account_move.default_selling_mode', default='retail'),
    )
    """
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
   
