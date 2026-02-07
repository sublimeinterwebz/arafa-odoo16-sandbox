from odoo import models, fields, api, _
from odoo.exceptions import UserError  # Import UserError at the beginning of your file
import logging
_logger = logging.getLogger(__name__)

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    lot_id = fields.Many2one(
    'stock.lot', 'Barcode',
    domain="[('product_id', '=', product_id), ('company_id', '=', company_id), ('quantity', '>', 0)]",
    check_company=True
    )

    lot_name = fields.Char(
        string="Lot Name",
        compute="_compute_lot_name",
        store=True,
        readonly=False,
        help="Lot name automatically assigned when conditions are met.",
    )
    
    select_print = fields.Boolean(string='Select',default=True)

    def _generate_lot_name_sequence(self):
        """Generates the next sequence for stock.lot.serial."""
        return self.env['ir.sequence'].next_by_code('stock.lot.serial')

    @api.depends('qty_done')
    def _compute_lot_name(self):
        """Assign `lot_name` when conditions are met."""
        for move in self:
            if (
                move.product_id
                and move.product_id.product_tmpl_id.lot_bar_gen
                and move.product_id.tracking == 'lot'
                and move.qty_done > 0
            ):
                # Generate sequence and assign to lot_name
                lot_name = self._generate_lot_name_sequence()
                move.lot_name = lot_name

    




    

  