import hashlib
import json
import logging
import re
import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Prepare rendering values and make API call to Fawry to obtain redirect URL."""
        self = self.sudo()

        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'fawry':
            return res

        # 1. Clean Reference
        clean_ref = self.reference.replace("-", "")
        customer_profile_id = (
            str(self.partner_id.id) if self.partner_id else "1"
        )

        # 2. Sanitize Customer Name (Prevents Fawry 500 Java encoding crash on non-ASCII/Arabic)
        raw_name = self.partner_id.name or "Guest"
        ascii_name = re.sub(r'[^a-zA-Z\s]', '', raw_name).strip()
        customer_name = (
            ascii_name
            if len(ascii_name) >= 2
            else f"Customer {customer_profile_id}"
        )

        # 3. Format Mobile Number strictly (Must be 11 digits starting with 01)
        raw_mobile = self.partner_id.mobile or self.partner_id.phone or ""
        digits_only = ''.join(filter(str.isdigit, str(raw_mobile)))

        if digits_only.startswith('20') and len(digits_only) == 12:
            clean_mobile = digits_only[1:]  # Strip leading 2 -> 01xxxxxxxxx
        elif len(digits_only) == 11 and digits_only.startswith('01'):
            clean_mobile = digits_only
        else:
            clean_mobile = "01000000000"  # Safe default fallback

        # 4. Strict Decimal Formatting for Signature & Payload
        amount_float = round(float(self.amount), 2)
        formatted_amount = "{:.2f}".format(amount_float)

        merchant_code = (self.provider_id.fawry_merchant_code or "").strip()
        secret_key = (self.provider_id.fawry_secret_key or "").strip()

        base_url = self.get_base_url().rstrip('/')
        return_url = f"{base_url}/payment/fawry/return"

        item_id = "1"
        item_qty = "1"

        # 5. Calculate Express Checkout Signature Hash
        hash_string = f"{merchant_code}{clean_ref}{customer_profile_id}{return_url}{item_id}{item_qty}{formatted_amount}{secret_key}"
        secure_hash = hashlib.sha256(hash_string.encode('utf-8')).hexdigest()

        # 6. Payload Construction
        payload = {
            "merchantCode": merchant_code,
            "merchantRefNum": clean_ref,
            "customerProfileId": customer_profile_id,
            "customerMobile": clean_mobile,
            "customerEmail": self.partner_id.email or "guest@example.com",
            "customerName": customer_name,
            "amount": amount_float,
            "currencyCode": "EGP",
            "returnUrl": return_url,
            "signature": secure_hash,
            "chargeItems": [
                {
                    "itemId": item_id,
                    "description": f"Order {clean_ref}",
                    "price": amount_float,
                    "quantity": 1,
                }
            ],
        }

        _logger.info("Fawry Request Payload: %s", json.dumps(payload))

        # 7. Endpoint URL Determination
        is_prod = getattr(self.provider_id, 'state', 'test') == 'enabled'
        domain = "atfawry.com" if is_prod else "atfawry.fawrystaging.com"
        api_url = f"https://{domain}/fawrypay-api/api/payments/init"

        try:
            headers = {'Content-Type': 'application/json; charset=utf-8'}
            response = requests.post(
                api_url, json=payload, headers=headers, timeout=15
            )

            _logger.info(
                "Fawry Raw Response Status: %s | Body: %s",
                response.status_code,
                response.text,
            )

            if response.status_code != 200:
                error_msg = (
                    f"Fawry API {response.status_code} Error: {response.text}"
                )
                _logger.error(error_msg)
                raise UserError(error_msg)

            response_text = response.text.strip()

            if response_text.startswith('http'):
                redirect_url = response_text
            else:
                try:
                    data = response.json()
                    redirect_url = (
                        data.get('paymentUrl')
                        or data.get('url')
                        or data.get('redirectUrl')
                    )
                except ValueError:
                    _logger.error(
                        "Fawry Unexpected Non-URL Response: %s", response_text
                    )
                    raise UserError(
                        f"Unexpected Fawry Response: {response_text}"
                    )

            if not redirect_url:
                raise UserError(
                    "Fawry response succeeded but no redirection URL was found."
                )

        except Exception as e:
            if isinstance(e, UserError):
                raise e
            raise UserError(f"Connection Failed: {str(e)}")

        processing_values.update({'api_url': redirect_url})
        return processing_values

    @api.model
    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """Locate transaction record using Fawry response references."""
        tx = super()._get_tx_from_notification_data(
            provider_code, notification_data
        )
        if provider_code != 'fawry' or tx:
            return tx

        merchant_ref = (
            notification_data.get('merchantRefNum')
            or notification_data.get('merchantRefNumber')
            or notification_data.get('merchantRef')
        )

        fawry_ref = notification_data.get(
            'referenceNumber'
        ) or notification_data.get('fawryRefNumber')

        # 1. Match by Merchant Reference
        if merchant_ref:
            tx = self.search(
                [
                    ('provider_code', '=', 'fawry'),
                    ('reference', '=', merchant_ref),
                ],
                limit=1,
            )

            if not tx:
                pending_txs = self.search([
                    ('provider_code', '=', 'fawry'),
                    ('state', 'in', ['draft', 'pending', 'authorized']),
                ])
                for pending in pending_txs:
                    if pending.reference.replace('-', '') == merchant_ref:
                        return pending

        # 2. Match by Provider Reference if set
        if not tx and fawry_ref:
            tx = self.search(
                [
                    ('provider_code', '=', 'fawry'),
                    ('provider_reference', '=', fawry_ref),
                ],
                limit=1,
            )

        return tx

    def _process_notification_data(self, notification_data):
        """Update transaction state based on Fawry return response."""
        super()._process_notification_data(notification_data)
        if self.provider_code != 'fawry':
            return

        status_code = str(notification_data.get('statusCode', ''))
        order_status = notification_data.get('orderStatus', '')
        status_desc = notification_data.get(
            'statusDescription', ''
        ) or notification_data.get('statusReason', '')
        fawry_ref = notification_data.get(
            'referenceNumber'
        ) or notification_data.get('fawryRefNumber', '')

        if fawry_ref:
            self.provider_reference = fawry_ref

        # Success Case
        if status_code in ['200', '2000'] or order_status == 'PAID':
            self._set_done()
            _logger.info(
                "Fawry transaction %s marked as DONE", self.reference
            )

        # Explicit User Cancellation
        elif status_code in ['99997'] or order_status in ['CANCELED', 'CANCELLED']:
            self._set_canceled(
                state_message=status_desc or "Payment was canceled by user."
            )
            _logger.info(
                "Fawry transaction %s CANCELED by user", self.reference
            )

        # Failed / Declined -> Mark as ERROR so Odoo shows "Payment Failed, Try Again"
        else:
            error_msg = status_desc or f"Payment failed with code {status_code}. Please try again."
            self._set_error(error_msg)
            _logger.info(
                "Fawry transaction %s set to ERROR: %s",
                self.reference,
                error_msg,
            )