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

    name = fields.Char(compute="_compute_name", store=True, readonly=True, required=True)

    @api.model
    def create(self, vals):
        #"""Ensure 'name' is populated before creation."""
        attribute_id = vals.get('attribute_id')
        attribute = self.env['product.attribute'].browse(attribute_id)

        if attribute and attribute.quantifiable:
            vals['name'] = vals.get('size_name', 'Unnamed Size')
        else:
            vals['name'] = vals.get('name_b', 'Unnamed Value')

        return super(PAV_extension, self).create(vals)

    @api.depends('size_name', 'name_b', 'attribute_id.quantifiable')
    def _compute_name(self):
        #"""Compute 'name' after creation."""
        for rec in self:
            if rec.attribute_id and rec.attribute_id.quantifiable:
                rec.name = rec.size_name or "Unnamed Size"
            else:
                rec.name = rec.name_b or "Unnamed Value"