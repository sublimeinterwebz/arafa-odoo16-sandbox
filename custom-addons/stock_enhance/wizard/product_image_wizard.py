from odoo import models, fields, api, _
from odoo.exceptions import UserError

class ProductImageUpdate(models.TransientModel):
    _name = 'product.image.update.wizard'
    _description = 'Product Image Update Wizard'

    # We make these NOT required at the database level to avoid the Validation Error
    res_model = fields.Char(string="Resource Model")
    res_id = fields.Integer(string="Resource ID")
    new_image = fields.Binary(string="Upload Photo", required=True)

    def action_apply(self):
        self.ensure_one()
        model = self.res_model or self._context.get('active_model')
        res_id = self.res_id or self._context.get('active_id')
        
        if model and res_id and self.new_image:
            # Browse the record using sudo to ensure we can read the image field
            record = self.env[model].sudo().browse(res_id)
            
            # Check if the image field is already populated
            if record.image_1920:
                raise UserError(_(
                    "This product already has a photo. "
                    "Sales users are not permitted to overwrite existing images. "
                    "Please contact your administrator if the current photo needs to be changed."
                ))
            
            # If the field is null, proceed with the save
            record.write({
                'image_1920': self.new_image
            })
            
        return {'type': 'ir.actions.act_window_close'}