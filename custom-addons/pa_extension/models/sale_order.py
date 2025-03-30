from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError
import json
from odoo.tools.misc import formatLang

class SalesOrder(models.Model):
    _inherit = 'sale.order.line'
    qf_value = fields.Float (string = "Quantity Factor", related="product_id.qf_value", store=True)
    tq = fields.Float(compute='_compute_tq', store=True, string="TQ")
    product_uom_qty = fields.Float(string='Count')

    @api.depends('product_uom_qty', 'qf_value')
    def _compute_tq(self):
        for line in self:
            line.tq = line.product_uom_qty * line.qf_value

    def _convert_to_tax_base_line_dict(self):
        """ Convert the current record to a dictionary in order to use the generic taxes computation method
        defined on account.tax.

        :return: A python dictionary.
        """
        self.ensure_one()
        return self.env['account.tax']._convert_to_tax_base_line_dict(
            self,
            partner=self.order_id.partner_id,
            currency=self.order_id.currency_id,
            product=self.product_id,
            taxes=self.tax_id,
            price_unit=self.price_unit,
            quantity=self.tq,
            discount=self.discount,
            price_subtotal=self.price_subtotal,
        )