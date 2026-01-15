from odoo import models, fields, api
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
    size_name = fields.Text(string='Carpet Size', compute='_compute_size_name')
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
    

    @api.depends('width', 'length', 'roll')            
    def _compute_size_name(self):
        for record in self:
            if record.roll:
                record.size_name = f"Roll W {str(record.width)}"
            else:
                # Wrap the string in LTR markers
                record.size_name = "\u202a%.1f x %.1f\u202c" % (record.width, record.length)
                

    def _inverse_name(self):
            """ 
            We need an inverse method so Odoo knows the field is editable.
            Since we removed name_b, we don't need to 'push' the value anywhere,
            but the presence of this method prevents the compute from wiping 
            manual changes when the record is saved.
            """
            pass
"""  
    def write(self, vals):
        for record in self:
            # 1. Determine the Attribute ID (from vals or existing record)
            attr_id = vals.get('attribute_id', record.attribute_id.id)

            # 2. Determine the Name being saved
            # If name isn't in vals, we use the record's existing name
            name_to_test = vals.get('name', record.name)

            # --- NULL VALUE CHECK ---
            if not name_to_test or not str(name_to_test).strip() or name_to_test in ["new", "New Value"]:
                raise ValidationError("Input Required: Please provide a valid name for this attribute.")

            # --- UNIQUE CHECK (Within the same Attribute) ---
            # Search for other values with the same name under the same attribute
            # We exclude the current record ID to allow updating without self-conflict
            existing_value = self.env['product.attribute.value'].search([
                ('attribute_id', '=', attr_id),
                ('name', '=', name_to_test),
                ('id', '!=', record.id)
            ], limit=1)

            if existing_value:
                raise ValidationError(f"The value '{name_to_test}' already exists for this attribute. Please use a unique name.")

        return super(PAV_extension, self).write(vals)


    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            attribute_id = vals.get('attribute_id')
            attribute = self.env['product.attribute'].browse(attribute_id)
            
            if attribute.quantifiable:
                # 1. Force the values to be floats (default to 1.0)
                width_val = float(vals.get('width', 1.0))
                length_val = float(vals.get('length', 1.0))
                is_roll = vals.get('roll', False)

                # 2. Format to exactly one decimal place (e.g., 6.0)
                # %.1f ensures that 6 becomes "6.0" and 6.5 remains "6.5"
                w = "%.1f" % width_val
                l = "%.1f" % length_val

                if is_roll:
                    generated_name = f"Roll W {w}"
                else:
                    generated_name = f"{w} x {l}"
                
                # 3. Apply to both name and name_b immediately
                vals['name'] = generated_name
                vals['name_b'] = generated_name
            else:
                # Standard logic for non-quantifiable
                if 'name' in vals and 'name_b' not in vals:
                    vals['name_b'] = vals['name']
                elif 'name_b' in vals and 'name' not in vals:
                    vals['name'] = vals['name_b']
                    
        return super(PAV_extension, self).create(vals_list)
    
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Fetch the attribute to check quantifiable status
            attribute = self.env['product.attribute'].browse(vals.get('attribute_id'))
            
            if attribute.quantifiable:
                # Replicate the logic from _compute_size_name
                # We use vals.get with a default to avoid KeyError
                w = str(vals.get('width', 1.0))
                l = str(vals.get('length', 1.0))
                is_roll = vals.get('roll', False)

                if is_roll:
                    generated_name = f"Roll W {w}"
                else:
                    generated_name = "{} x {}".format(w, l)
                
                # Populate BOTH fields to satisfy database constraints
                vals['name'] = generated_name
                vals['name_b'] = generated_name
            else:
                # Logic for non-quantifiable attributes (manual editing)
                if 'name' in vals and 'name_b' not in vals:
                    vals['name_b'] = vals['name']
                elif 'name_b' in vals and 'name' not in vals:
                    vals['name'] = vals['name_b']
                # If both are missing, use your default from the field definition
                elif 'name' not in vals and 'name_b' not in vals:
                    vals['name'] = vals['name_b'] = 'new'
                    
        return super(PAV_extension, self).create(vals_list)
"""    

    

    

    