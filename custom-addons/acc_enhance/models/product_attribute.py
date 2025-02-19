from odoo import models, fields, api
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero


class PAV_extension(models.Model):
    _inherit = 'product.attribute.value'
    generic_extra_price = fields.Float(string="Extra Price", default = 0)
    
  