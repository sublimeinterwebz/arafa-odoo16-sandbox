from odoo import models, fields, api

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    origin_cn = fields.Boolean(string='From Credit Note',default=False)

class StockReturnPicking(models.TransientModel):
    _inherit = 'stock.return.picking'

    # no decorator, catch all positional & keyword args
    def create_returns(self, *args, **kwargs):
        # 1) Run the original wizard logic with whatever was passed
        result = super(StockReturnPicking, self).create_returns(*args, **kwargs)

        # 2) If we came from your invoice button, mark the new picking
        picking_id = result.get('res_id')
        if self.env.context.get('return_from_credit_note') and picking_id:
            self.env['stock.picking'].browse(picking_id).write({'origin_cn': True})

        return result