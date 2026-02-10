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
            
            if move.lot_name:
                continue

            if (
                move.product_id
                and move.product_id.product_tmpl_id.lot_bar_gen
                and move.product_id.tracking == 'lot'
                and move.qty_done > 0
            ):
                # Generate sequence and assign to lot_name
                lot_name = self._generate_lot_name_sequence()
                move.lot_name = lot_name

            elif (
                move.product_id
                and move.roll
                and move.product_id.tracking != 'serial'
                and move.qty_done > 0
            ):
                # Generate sequence and assign to lot_name
                lot_name = self._generate_lot_name_sequence()
                move.lot_name = lot_name


    def _action_done(self):
        # 1. Handle non-tracked products with lot names BEFORE Odoo skips them
        for ml in self:
            if ml.product_id.tracking == 'none' and ml.lot_name and not ml.lot_id and ml.roll:
                # Search for existing lot
                existing_lot = self.env['stock.lot'].search([
                    ('product_id', '=', ml.product_id.id),
                    ('name', '=', ml.lot_name),
                    ('company_id', '=', ml.company_id.id)
                ], limit=1)
                
                if existing_lot:
                    ml.lot_id = existing_lot
                else:
                    # Create the lot manually
                    new_lot = self.env['stock.lot'].create({
                        'name': ml.lot_name,
                        'product_id': ml.product_id.id,
                        'company_id': ml.company_id.id,
                    })
                    ml.lot_id = new_lot

        # 2. Now call the original method. 
        # Since we've already filled 'lot_id', Odoo's Quant updates 
        # (at the bottom of your snippet) will include the lot!
        return super(StockMoveLine, self)._action_done()



    

  