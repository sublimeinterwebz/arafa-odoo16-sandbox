from odoo import models, fields, api

class UserDiscountConfig(models.Model):
    _name = 'user.discount.config'
    _description = 'User Discount Configuration'

    user_id = fields.Many2one(
        'res.users',
        string="User",
        required=True,
        ondelete='cascade',
        help="The user this discount configuration applies to."
    )
    discount_limit = fields.Float(
        string="Discount Limit (%)",
        help="Maximum discount allowed for this user."
    )

    discount_cap = fields.Float(
        string="Capped at",
        help="Keep zero to disable the cap. This is the maximum discount amount in currency that can be applied, regardless of the percentage limit."
    )

class ResUsers(models.Model):
    _inherit = 'res.users'

    discount_limit = fields.Float(
        string="Discount Limit (%)",
        compute='_compute_discount_limit',
        inverse='_set_discount_limit',
        help="Maximum extra discount allowed for this user for Customer Invoices as a percentage of the total.",
        store=False  # Do not store the value in the res.users table
    )

    def _compute_discount_limit(self):
        for user in self:
            # Look for a related discount config record
            config = self.env['user.discount.config'].search([('user_id', '=', user.id)], limit=1)
            user.discount_limit = config.discount_limit if config else 0.0

    def _set_discount_limit(self):
        for user in self:
            config = self.env['user.discount.config'].search([('user_id', '=', user.id)], limit=1)
            if config:
                config.discount_limit = user.discount_limit
            else:
                # Create a new discount configuration record if one does not exist
                self.env['user.discount.config'].create({
                    'user_id': user.id,
                    'discount_limit': user.discount_limit,
                })

    discount_cap = fields.Float(
        string="Capped at",
        compute='_compute_discount_cap',
        inverse='_set_discount_cap',
        help="If Zero its inactive. The maximum discount amount in currency that can be applied, regardless of the percentage limit.",
        store=False  # Do not store the value in the res.users table
    )

    def _compute_discount_cap(self):
        for user in self:
            # Look for a related discount config record
            config = self.env['user.discount.config'].search([('user_id', '=', user.id)], limit=1)
            user.discount_cap = config.discount_cap if config else 0.0

    def _set_discount_cap(self):
        for user in self:
            config = self.env['user.discount.config'].search([('user_id', '=', user.id)], limit=1)
            if config:
                config.discount_cap = user.discount_cap
            else:
                # Create a new discount configuration record if one does not exist
                self.env['user.discount.config'].create({
                    'user_id': user.id,
                    'discount_cap': user.discount_cap,
                })