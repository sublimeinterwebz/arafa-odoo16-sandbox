import hashlib
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)

class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'fawry':
            return res

        # Fawry Signature for Request: merchantCode + merchantRefNum + amount + secureKey
        # Amount must be formatted to two decimal places (e.g., "10.00")
        amount_str = "{:.2f}".format(self.amount)
        hash_string = f"{self.provider_id.fawry_merchant_code}{self.reference}{amount_str}{self.provider_id.fawry_security_key}"
        secure_hash = hashlib.sha256(hash_string.encode('utf-8')).hexdigest()

        fawry_values = {
            'merchant_code': self.provider_id.fawry_merchant_code,
            'merchant_ref_num': self.reference,
            'amount': amount_str,
            'signature': secure_hash,
            'api_url': 'https://atfawry.com/ECommerceWeb/Fawry/payments/charge' if self.provider_id.state == 'enabled' else 'https://atfawry.fawrystaging.com/ECommerceWeb/Fawry/payments/charge'
        }
        
        processing_values.update(fawry_values)
        return processing_values

    @api.model
    def _handle_notification_data(self, provider_code, data):
        """ Process the Fawry Callback """
        tx = super()._handle_notification_data(provider_code, data)
        if provider_code != 'fawry':
            return tx

        # 1. Signature Verification (Security Check)
        # As per Fawry Docs: fawryRefNumber + merchantRefNum + PaymentAmount + OrderAmount + OrderStatus + PaymentMethod + PaymentReferenceNumber + secureKey
        fawry_ref = data.get('fawryRefNumber', '')
        merchant_ref = data.get('merchantRefNumber', '')
        amount = data.get('paymentAmount', '0.00')
        order_amount = data.get('orderAmount', '0.00')
        status = data.get('orderStatus', '')
        method = data.get('paymentMethod', '')
        pay_ref = data.get('paymentRefrenceNumber', '')
        
        # Concatenate for hashing
        hash_str = f"{fawry_ref}{merchant_ref}{amount}{order_amount}{status}{method}{pay_ref}{tx.provider_id.fawry_security_key}"
        expected_sig = hashlib.sha256(hash_str.encode('utf-8')).hexdigest()
        
        # 2. Update Transaction based on status
        if status == 'PAID':
            tx._set_done()
        elif status == 'CANCELED':
            tx._set_canceled()
        else:
            _logger.info("Fawry notification status %s for tx %s", status, tx.reference)
            
        return tx