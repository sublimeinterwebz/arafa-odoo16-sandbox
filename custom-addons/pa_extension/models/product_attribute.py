from odoo import models, fields, api, _
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero
from odoo.exceptions import ValidationError


class PA_extension(models.Model):
    _inherit = 'product.attribute'
    quantifiable = fields.Boolean(string="Quantifiable", default=False)

    def action_open_attribute_form(self):
        self.ensure_one()
        
        # Identify the target view based on the boolean
        if self.quantifiable:
            view_id = self.env.ref('pa_extension.product_attribute_view_form_qf').id
        else:
            view_id = self.env.ref('product.product_attribute_view_form').id

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'product.attribute',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(view_id, 'form')],
            'target': 'current',
        }
    
    def action_open_attribute_custom(self):
        self.ensure_one()
        
        # 1. Decide which XML View to load
        if self.quantifiable: # Ensure this field name matches your model
            # Use raise_if_not_found=False to avoid crashing if the view ID is wrong
            view = self.env.ref('pa_extension.product_attribute_view_form_qf', raise_if_not_found=False)
        else:
            view = self.env.ref('product.product_attribute_view_form')

        # Fallback if view not found
        if not view:
             view = self.env.ref('product.product_attribute_view_form')

        # 2. Return the Action
        return {
            'name': 'Attribute Setup',
            'type': 'ir.actions.act_window',
            'res_model': 'product.attribute',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'target': 'current', # Use 'new' if you prefer a pop-up window
        }

    def get_formview_action(self, access_uid=None):
        """
        This method is triggered by Odoo whenever a Many2one link 
        pointing to this record is clicked.
        """
        res = super(PA_extension, self).get_formview_action(access_uid=access_uid)
        
        # Check our custom logic
        if self.quantifiable:
            # Get the ID of your custom form view
            view_id = self.env.ref('pa_extension.product_attribute_view_form_qf', raise_if_not_found=False)
            if view_id:
                # Override the view ID in the action dictionary
                res['views'] = [(view_id.id, 'form')]
        
        return res

class ProductTemplateAttributeLine(models.Model):
    _inherit = 'product.template.attribute.line'

    def action_open_attribute_custom(self):
        """
        This is the controller. When the user clicks the attribute name,
        we check the attribute's properties and choose the view.
        """
        self.ensure_one()
        attribute = self.attribute_id

        # 1. Determine the View ID
        if attribute.quantifiable: # Your custom boolean field
            view_id = self.env.ref('pa_extension.product_attribute_view_form_qf').id
        else:
            view_id = self.env.ref('product.product_attribute_view_form').id

        # 2. Return the Action to open that specific view
        return {
            'name': 'Attribute details',
            'type': 'ir.actions.act_window',
            'res_model': 'product.attribute',
            'res_id': attribute.id,
            'view_mode': 'form',
            'views': [(view_id, 'form')],
            'target': 'current',
        }