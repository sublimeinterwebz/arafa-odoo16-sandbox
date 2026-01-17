from odoo import models, fields, api, _
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero
from odoo.exceptions import ValidationError


class PA_extension(models.Model):
    _inherit = 'product.attribute'
    quantifiable = fields.Boolean(string="Quantifiable", default=False)
    

class PAV_extension(models.Model):
    _inherit = 'product.attribute.value'
    name_b = fields.Char(string="Name", default='new', required=False)
    width = fields.Float(string="Width", default=1)
    length = fields.Float(string="Length", default=1)
    roll = fields.Boolean(string="Carpet Roll", default=False)
    qf = fields.Float(string="Quantity Factor", compute='_compute_area', store=True)
    size_name = fields.Text(string='Carpet Size', compute='_compute_size_name',store=False)
    name = fields.Char(
        compute="_compute_name", 
        inverse="_inverse_name",
        store=True, 
        readonly=False, 
        required=False,
        #default="new"
    )

    @api.depends('size_name', 'attribute_id.quantifiable')
    def _compute_name(self):
        for rec in self:
            # ONLY assign to rec.name here
            if rec.attribute_id.quantifiable:
                rec.name = f"\u202a{rec.size_name}\u202c" or "Unnamed Size"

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
                formated_sizename = "{} x {}".format(str(record.width), str(record.length))
                record.size_name = f"\u202a{formated_sizename}\u202c"

    def _inverse_name(self):
            """ 
            We need an inverse method so Odoo knows the field is editable.
            Since we removed name_b, we don't need to 'push' the value anywhere,
            but the presence of this method prevents the compute from wiping 
            manual changes when the record is saved.
            """
            pass
    
    @api.constrains('name', 'attribute_id')
    def _check_duplicates(self):
        # This forces Odoo to write pending compute changes to the DB 
        # so that 'search' can actually see them.
        self.flush_recordset(['name', 'attribute_id'])
        
        for record in self:
            if not record.name:
                continue
                
            # Search for the name (which now includes the Unicode markers)
            duplicate = self.env['product.attribute.value'].search([
                ('id', '!=', record.id),
                ('attribute_id', '=', record.attribute_id.id),
                ('name', '=', record.name)
            ], limit=1)

            if duplicate:
                # Check if this is a size_name based attribute to give a better error
                msg = _("The value '%s' already exists for this attribute.") % record.name
                if record.attribute_id.quantifiable:
                    msg = _("The size '%s' already exists.") % record.size_name
                raise ValidationError(msg)

"""        
    @api.constrains('name', 'size_name', 'attribute_id')
    def _check_duplicates(self):
        for record in self:
            # We search the database for any OTHER record with the same values
            # under the same attribute parent.
            
            if record.name:
                duplicate_name = self.search([
                    ('id', '!=', record.id),
                    ('attribute_id', '=', record.attribute_id.id),
                    ('name', '=', record.name)
                ], limit=1)
                if duplicate_name:
                    raise ValidationError(_("Duplicate detected: The name '%s' is already used for this attribute.") % record.name)

"""           