from odoo import models, fields, api
from collections import defaultdict
from odoo.exceptions import UserError
import logging
from odoo.tools.misc import format_datetime
import datetime

_logger = logging.getLogger(__name__)

class InvoiceLineGroup(models.Model):
    _name = 'receipt.lines.grouped'
    _description = 'Grouped Invoice Lines by Product, Price, Discount'
    _order = 'move_id'

    move_id = fields.Many2one('account.move', string='Invoice', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product Variant', required=True)
    discount = fields.Float(string='Discount (%)', digits=(16, 8))
    price_unit = fields.Float(string='Unit Price', digits=(16, 8))
    sub_total = fields.Float(string='SubTotal', digits=(16, 8))
    qty = fields.Float(string='Total Quantity', digits='Product Unit of Measure')
    tq_total = fields.Float(string='Total TQ', digits=(16, 2))
    count = fields.Float(string='Count')
    product_tracking = fields.Selection(
        related='product_id.tracking',
        string='Tracking Type',
        readonly=True,
        store=True,
    )

class AccountMove(models.Model):
    _inherit = 'account.move'

    receipt_line_ids = fields.One2many(
        comodel_name='receipt.lines.grouped',
        inverse_name='move_id',
        string='Receipt Lines'
    )

    def compute_grouped_lines(self):
        for move in self:
            try:
                # Clean existing
                move.receipt_line_ids.unlink()
                groups = defaultdict(lambda: {
                    'qty': 0.0,
                    'tq_total': 0.0,
                    'sub_total': 0.0,
                    'count': 0
                })

                for line in move.invoice_line_ids:
                    if not line.product_id:
                        continue  # Ignore incomplete lines

                    key = (
                        line.product_id.id,
                        round(line.discount or 0.0, 8),
                        round(line.price_unit or 0.0, 8),
                    )

                    groups[key]['qty'] += line.quantity or 0.0
                    groups[key]['tq_total'] += line.tq or 0.0
                    groups[key]['sub_total'] += line.price_subtotal or 0.0
                    groups[key]['count'] += 1  # Increment count of this product+discount+price group

                for (product_id, discount, price_unit), values in groups.items():
                    self.env['receipt.lines.grouped'].create({
                        'move_id': move.id,
                        'product_id': product_id,
                        'discount': discount,
                        'price_unit': price_unit,
                        'qty': values['qty'],
                        'tq_total': values['tq_total'],
                        'sub_total': values['sub_total'],
                        'count': values['count'],  # New count field
                    })
            except Exception as e:
                _logger.error("Failed to compute grouped lines for move %s: %s", move.name, str(e))

class ReportReceiptLines(models.AbstractModel):
    _name = 'report.acc_enhance.report_receipt'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['account.move'].browse(docids)
        company = self.env.company  # This gets the current company

        for doc in docs:
            doc.compute_grouped_lines()
        return {
            'doc_ids': docids,
            'doc_model': 'account.move',
            'docs': docs,
            'format_datetime': format_datetime,  # <== this line makes it available
            'datetime': datetime,                # <== so you can use datetime.datetime.now()
            'company': company,  # Make sure this line is included
        }

 


