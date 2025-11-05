from odoo import models, api

class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model
    def name_get(self):
        """Display partner name along with mobile number in dropdowns."""
        result = []
        for partner in self:
            name = partner.name or ''
            if partner.mobile:
                name = f"{name} ({partner.mobile})"
            elif partner.phone:
                name = f"{name} ({partner.phone})"
            result.append((partner.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Allow searching by name, mobile, or phone."""
        args = args or []
        domain = []
        if name:
            domain = ['|', '|',
                      ('name', operator, name),
                      ('mobile', operator, name),
                      ('phone', operator, name)]
        partners = self.search(domain + args, limit=limit)
        return partners.name_get()