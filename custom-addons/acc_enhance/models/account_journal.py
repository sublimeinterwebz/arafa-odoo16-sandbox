from odoo import models, fields

class AccountJournal(models.Model):
    _inherit = 'account.journal'

    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('transfer', 'Transfer'),
    ], string='Payment Method')
