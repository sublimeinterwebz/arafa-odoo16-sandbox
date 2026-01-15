from odoo import models, fields, api
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero


class P_category(models.Model):
    _inherit = 'product.category'
    # 1. Keep 'name' translated and indexed
    name = fields.Char('Name', index='trigram', required=True, translate=True)
    
    # 2. Keep 'complete_name' stored so the Many2one lookup doesn't break.
    # We remove translate=True here because we will handle it dynamically.
    complete_name = fields.Char(
        'Complete Name', 
        compute='_compute_complete_name', 
        recursive=True, 
        store=True
    )

    # 3. This forces the UI to always show the translated version
    def name_get(self):
        result = []
        for record in self:
            # We re-calculate the name on the fly in the user's language
            name = record.name
            parent = record.parent_id
            while parent:
                name = f"{parent.name} / {name}"
                parent = parent.parent_id
            result.append((record.id, name))
        return result

    # 4. This ensures that when you type in the Many2one, it searches the translated 'name'
    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        args = args or []
        if name and isinstance(name, str):
            # 1. Handle breadcrumb searches (e.g., "Food / Fruit")
            # We take the last part of the string to find the actual category
            name_parts = name.split(' / ')
            search_name = name_parts[-1]
            
            # 2. Build a domain that looks at the name of the category
            domain = [('name', operator, search_name)] + args
            
            # 3. If there were parent parts in the search string, 
            # filter the results to ensure the parent matches too
            if len(name_parts) > 1:
                parent_name = name_parts[-2]
                domain = [('parent_id.name', operator, parent_name)] + domain
                
            return self._search(domain, limit=limit, access_rights_uid=name_get_uid)
            
        return super(P_category, self)._name_search(name, args=args, operator=operator, limit=limit, name_get_uid=name_get_uid)

    complete_name_stored = fields.Char('Complete Name Stored', compute='_compute_complete_name_stored', recursive=True, store=True)

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name_stored(self):
        for category in self:
            if category.parent_id:
                category.complete_name_stored = '%s / %s' % (category.parent_id.complete_name_stored, category.name)
            else:
                category.complete_name_stored = category.name


