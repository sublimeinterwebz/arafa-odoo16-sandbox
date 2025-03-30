from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError
import json
from odoo.tools.misc import formatLang

class SalesOrder(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('product_id')
    def _onchange_product_id_set_price_before_discount(self):
        """Set the original price before discount when selecting a product."""
        for line in self:
            line.discount = line.product_id.product_discount

