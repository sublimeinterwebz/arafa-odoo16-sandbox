from odoo import models, fields

class ResUsers(models.Model):
    _inherit = 'res.users'

    max_payment_difference = fields.Float(
        string="Max Payment Difference (%)",
        help="Maximum allowable payment difference when marking an invoice as fully paid."
    )
