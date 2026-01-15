from odoo import models, fields, api
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero


class PA_extension(models.Model):
    _inherit = 'product.attribute'
    quantifiable = fields.Boolean(string="Quantifiable", default=False)
    

class PAV_extension(models.Model):
    _inherit = 'product.attribute.value'
    name_b = fields.Char(string="Name", default='new', required=True)
    width = fields.Float(string="Width", default=1)
    length = fields.Float(string="Length", default=1)
    roll = fields.Boolean(string="Carpet Roll", default=False)
    qf = fields.Float(string="Quantity Factor", compute='_compute_area', store=True)
    size_name = fields.Text(string='Carpet Size', compute='_compute_size_name')
    name = fields.Char(
        compute="_compute_name", 
        inverse="_inverse_name",
        store=True, 
        readonly=False, 
        required=True
    )

    @api.depends('size_name', 'name_b', 'attribute_id.quantifiable')
    def _compute_name(self):
        for rec in self:
            if rec.attribute_id and rec.attribute_id.quantifiable:
                rec.name = rec.size_name or "Unnamed Size"
            else:
                rec.name = rec.name_b or "Unnamed Value"

    def _inverse_name(self):
        for rec in self:
            # When user edits 'name', we push it to 'name_b' 
            # to satisfy the required=True constraint.
            if rec.attribute_id and not rec.attribute_id.quantifiable:
                rec.name_b = rec.name

    @api.model
    def create(self, vals):
        # 1. Fetch the attribute to check if it's quantifiable
        attribute_id = vals.get('attribute_id')
        attribute = self.env['product.attribute'].browse(attribute_id)

        if attribute and attribute.quantifiable:
            # Case A: Quantifiable - name should follow size_name
            # We ensure name_b gets a value anyway because it is required=True
            if 'size_name' in vals:
                vals['name'] = vals['size_name']
            
            if 'name_b' not in vals:
                # Fallback for the required constraint on name_b
                vals['name_b'] = vals.get('name') or 'Unnamed Size'
                
        else:
            # Case B: Not Quantifiable - name and name_b should be synced
            # If user provided 'name' but not 'name_b' (direct edit in UI)
            if 'name' in vals and 'name_b' not in vals:
                vals['name_b'] = vals['name']
            
            # If user provided 'name_b' but not 'name' (standard Odoo behavior/import)
            elif 'name_b' in vals and 'name' not in vals:
                vals['name'] = vals['name_b']

        return super(PAV_extension, self).create(vals)
    

    @api.depends('width', 'length')
    def _compute_area(self):
        for record in self:
            record.qf = record.width * record.length

    @api.onchange('roll')
    def _onchange_roll(self):
        for record in self:
            if record.roll:
                record.length = 1  # Set length to 1 if roll is True
            else:
                record.length = 1  # Or leave it to whatever logic you need        

    @api.depends('width', 'length', 'roll')
    def _compute_size_name(self):
        for record in self:
            if record.roll:
                # If roll is True, prefix the second float with 'roll'
                record.size_name = f"Roll W {str(record.width)}"
            else:
                # If roll is False, concatenate with 'x' in between
                #record.concatenated_value = f"{str(record.float1)} x {str(record.float2)}"
                record.size_name = "{} x {}".format(str(record.width), str(record.length))

    

    