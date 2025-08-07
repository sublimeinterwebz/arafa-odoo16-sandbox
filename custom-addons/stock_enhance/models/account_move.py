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
        default=lambda self: self.env['ir.config_parameter'].sudo().get_param('account_move.default_selling_mode', default='retail'),
    )

   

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

