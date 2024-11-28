from odoo import models, fields
from datetime import date

class AccountMove(models.Model):
    _inherit = 'account.move'

    invoice_date = fields.Date(default=fields.Date.today)
