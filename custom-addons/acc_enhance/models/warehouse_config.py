from odoo import models, fields, api

class UserWarehouseConfig(models.Model):
    _name = 'user.warehouse.config'
    _description = 'User Warehouse Configuration'

    user_id = fields.Many2one(
        'res.users',
        string="User",
        required=True,
        ondelete='cascade',
        help="The user this warehouse restriction applies to."
    )
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string="Allowed Warehouse",
        required=True
    )

class ResUsers(models.Model):
    _inherit = 'res.users'

    allowed_warehouse_ids = fields.Many2many(
        'stock.warehouse',
        'res_users_allowed_warehouse_rel',
        'user_id',
        'warehouse_id',
        string="Allowed Warehouses",
    )

    def write(self, vals):
        res = super().write(vals)
        if 'allowed_warehouse_ids' in vals:
            for user in self:
                # Remove existing
                self.env['user.warehouse.config'].search([
                    ('user_id', '=', user.id)
                ]).unlink()

                # Recreate from M2M
                for wh in user.allowed_warehouse_ids:
                    self.env['user.warehouse.config'].create({
                        'user_id': user.id,
                        'warehouse_id': wh.id,
                    })
        return res

    @api.model
    def create(self, vals):
        user = super().create(vals)
        if vals.get('allowed_warehouse_ids'):
            for wh in user.allowed_warehouse_ids:
                self.env['user.warehouse.config'].create({
                    'user_id': user.id,
                    'warehouse_id': wh.id,
                })
        return user

"""
class ResUsers(models.Model):
    _inherit = 'res.users'

    allowed_warehouse_ids = fields.Many2many(
        'stock.warehouse',
        string="Allowed Warehouses",
        compute="_compute_allowed_warehouses",
        inverse="_set_allowed_warehouses",
        store=False  # Do not store in res.users table
    )

    def _compute_allowed_warehouses(self):
        for user in self:
            configs = self.env['user.warehouse.config'].search([('user_id', '=', user.id)])
            user.allowed_warehouse_ids = configs.mapped('warehouse_id')

    def _set_allowed_warehouses(self):
        for user in self:
            # remove existing configs
            self.env['user.warehouse.config'].search([('user_id', '=', user.id)]).unlink()
            # create new configs
            for wh in user.allowed_warehouse_ids:
                self.env['user.warehouse.config'].create({
                    'user_id': user.id,
                    'warehouse_id': wh.id,
                })
"""