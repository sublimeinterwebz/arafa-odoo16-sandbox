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

    @api.onchange('lot_name')
    def _onchange_lot_name_mapping(self):
        """Automatically clean and translate Arabic keyboard input on lot/serial creation."""
        if self.lot_name:
            cleaned_name = self._map_arabic_to_qwerty(self.lot_name)
            if cleaned_name != self.lot_name:
                self.lot_name = cleaned_name

    def _map_arabic_to_qwerty(self, barcode_input):
        """Translates Arabic keyboard layout characters back to US QWERTY equivalents."""
        if not barcode_input:
            return barcode_input
            
        ar_to_en_map = {
            # Base Layer
            'ذ': '`', 'ض': 'q', 'ص': 'w', 'ث': 'e', 'ق': 'r', 'ف': 't', 
            'غ': 'y', 'ع': 'u', 'ه': 'i', 'خ': 'o', 'ح': 'p', 'ج': '[', 'د': ']',
            'ش': 'a', 'س': 's', 'ي': 'd', 'ب': 'f', 'ل': 'g', 
            'ا': 'h', 'ت': 'j', 'ن': 'k', 'م': 'l', 'ك': ';', 'ط': "'",
            'ئ': 'z', 'ء': 'x', 'ؤ': 'c', 'ر': 'v', 'لا': 'b', 
            'ى': 'n', 'ة': 'm', 'و': ',', 'ز': '.', 'ظ': '/',

            # Shift Layer
            'َ': 'Q', 'ً': 'W', 'ُ': 'E', 'ٌ': 'R', 'إ': 'Y', 'أ': 'H', 'آ': 'N', 
            '\'': 'M', '’': 'M', '÷': 'I', '×': 'O', '؛': 'P', '،': 'K', 
            'ْ': 'X', '}': 'C', '{': 'V', '~': 'Z', 'ِ': 'A', 'ٍ': 'S', 'ـ': 'J', 
        }
        
        translated_chars = [ar_to_en_map.get(char, char) for char in barcode_input]
        return "".join(translated_chars)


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



    

  