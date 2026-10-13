from odoo import models, fields, api

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    transaction_count = fields.Integer(
        string="Transaction Count", 
        compute='_compute_transaction_count'
    )

    @api.depends('transaction_ids')
    def _compute_transaction_count(self):
        for order in self:
            order.transaction_count = len(order.transaction_ids)

    def action_view_payment_transactions(self):
        self.ensure_one()
        action = {
            'name': 'Payment Transactions',
            'type': 'ir.actions.act_window',
            'res_model': 'payment.transaction',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.transaction_ids.ids)],
            'context': {'create': False},
        }
        # If there is exactly 1 transaction, open its form view directly
        if self.transaction_count == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.transaction_ids.id
            
        return action