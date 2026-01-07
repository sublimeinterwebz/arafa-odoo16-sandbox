from odoo import models, fields, api
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero


class P_category(models.Model):
    _inherit = 'product.category'
    name = fields.Char('Name', index='trigram', required=True, translate=True)
    #Make sure to import product category based on external IDs
    complete_name = fields.Char('Complete Name', compute='_compute_complete_name', recursive=True, store=False)
   
    complete_name_stored = fields.Char('Complete Name Stored', compute='_compute_complete_name_stored', recursive=True, store=True)

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name_stored(self):
        for category in self:
            if category.parent_id:
                category.complete_name_stored = '%s / %s' % (category.parent_id.complete_name_stored, category.name)
            else:
                category.complete_name_stored = category.name


