from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta

class AccountMove(models.Model):
    _inherit = 'account.move'

    invoice_date = fields.Date(default=fields.Date.today)

