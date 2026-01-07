from odoo import api, fields, models
from lxml import etree

class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        
        # Check if user belongs to the 'Allow' group
        # If they DON'T have it, we strip the export option
        if not self.env.user.has_group('prevent_export.group_allow_export'):
            for view_type in res['views']:
                view_obj = res['views'][view_type]
                
                # The 'Export' button in the 'Action' menu lives in the 'toolbar'
                if 'toolbar' in view_obj and 'export' in view_obj['toolbar']:
                    # This removes it from the 'Action' dropdown menu
                    view_obj['toolbar'].pop('export', None)
                    
                # Extra safety: force the 'export_xlsx' attribute to false on the arch
                if view_type == 'list' and 'arch' in view_obj:
                    # Simple string replacement is faster and safer for 'export_xlsx'
                    if 'export_xlsx="1"' in view_obj['arch']:
                        view_obj['arch'] = view_obj['arch'].replace('export_xlsx="1"', 'export_xlsx="0"')
                    elif '<tree' in view_obj['arch'] and 'export_xlsx="0"' not in view_obj['arch']:
                        view_obj['arch'] = view_obj['arch'].replace('<tree', '<tree export_xlsx="0"')

        return res

class ResUsers(models.Model):
    _inherit = 'res.users'

    # Assuming 'custom_group_ids_domain' is defined in the module you depend on (acc_enhance)
    # If not, you would need to define it here:
    # custom_group_ids_domain = fields.Many2many('res.groups', compute='_compute_custom_group_domain')

    @api.depends('name')
    def _compute_custom_group_domain(self):
        # 1. Call the original logic (from acc_enhance/sales_employees)
        # This populates the field with the initial list of groups
        super(ResUsers, self)._compute_custom_group_domain()

        # 2. Define the new XML ID to add
        new_xml_id = 'prevent_export.group_allow_export'
        new_group = self.env.ref(new_xml_id, raise_if_not_found=False)

        # 3. Append the new group ID to the existing many2many field
        if new_group:
            for user in self:
                # We use the (4, ID) command, which means "Add this ID to the set"
                # This preserves the groups added by the 'super' call
                user.custom_group_ids_domain = [(4, new_group.id)]