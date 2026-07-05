# -*- coding: utf-8 -*-

from odoo import api, models


class AccountPaymentMethod(models.Model):
    _inherit = 'account.payment.method'

    @api.model
    def _get_payment_method_information(self):
        """Allow the COD payment method on bank and cash journals."""
        res = super()._get_payment_method_information()
        res['cash_on_delivery'] = {
            **res.get('cash_on_delivery', {}),
            'mode': 'electronic',
            'domain': [('type', 'in', ('bank', 'cash'))],
        }
        return res
