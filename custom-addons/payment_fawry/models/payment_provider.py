from odoo import api, fields, models

class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('fawry', 'Fawry')],
        ondelete={'fawry': 'set default'}
    )
    fawry_merchant_code = fields.Char(
        string="Merchant Code",
        help="The merchant code provided by Fawry.",
        required_if_provider='fawry'
    )
    fawry_security_key = fields.Char(
        string="Security Key",
        help="The security key for hashing requests.",
        required_if_provider='fawry',
        groups='base.group_system'
    )

    @api.model
    def _get_payment_method_information(self):
        res = super()._get_payment_method_information()
        res['fawry'] = {'mode': 'unique', 'domain': [('type', '=', 'bank')]}
        return res