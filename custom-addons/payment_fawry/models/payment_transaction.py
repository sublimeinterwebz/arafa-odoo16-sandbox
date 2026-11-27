import hashlib
import json
import logging
import re
import secrets
import time

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    fawry_merchant_ref = fields.Char(
        string="Fawry Merchant Reference",
        readonly=True,
        copy=False,
        help="Unique merchantRefNum sent to Fawry for the latest payment attempt.",
    )
    fawry_redirect_url = fields.Char(
        string="Fawry Redirect URL",
        readonly=True,
        copy=False,
        help="Exact checkout URL returned by Fawry for the latest payment attempt.",
    )

    def _fawry_get_domain(self):
        self.ensure_one()
        is_prod = getattr(self.provider_id, 'state', 'test') == 'enabled'
        return "atfawry.com" if is_prod else "atfawry.fawrystaging.com"

    @staticmethod
    def _fawry_clean_mobile(raw_mobile):
        """Normalize Egyptian mobile numbers to 11 digits starting with 01."""
        digits = ''.join(filter(str.isdigit, str(raw_mobile or '')))
        if digits.startswith('00201') and len(digits) == 14:
            return digits[3:]  # 00201xxxxxxxxx -> 01xxxxxxxxx
        if digits.startswith('201') and len(digits) == 12:
            return digits[1:]  # 201xxxxxxxxx -> 01xxxxxxxxx
        if digits.startswith('1') and len(digits) == 10:
            return f"0{digits}"  # 1xxxxxxxxx -> 01xxxxxxxxx
        if digits.startswith('01') and len(digits) == 11:
            return digits
        return "01000000000"

    def _get_specific_rendering_values(self, processing_values):
        """Prepare rendering values and call Fawry init API to obtain checkout redirect URL."""
        self = self.sudo()

        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'fawry':
            return res

        # 1. Generate a unique alphanumeric merchantRefNum per attempt.
        # Fawry rejects duplicate merchantRefNum values with "Request already processed".
        clean_ref = re.sub(r'[^a-zA-Z0-9]', '', self.reference or '')
        unique_suffix = f"{int(time.time())}{secrets.token_hex(2).upper()}"
        merchant_ref_num = f"{clean_ref[:16]}{unique_suffix}"
        self.fawry_merchant_ref = merchant_ref_num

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

        # 3. Format Mobile Number strictly (11 digits starting with 01)
        raw_mobile = self.partner_id.mobile or self.partner_id.phone or ""
        clean_mobile = self._fawry_clean_mobile(raw_mobile)

        # 4. Strict Decimal Formatting for Signature & Payload
        amount_float = round(float(self.amount), 2)
        formatted_amount = "{:.2f}".format(amount_float)

        merchant_code = (self.provider_id.fawry_merchant_code or "").strip()
        secret_key = (self.provider_id.fawry_secret_key or "").strip()

        base_url = self.get_base_url().rstrip('/')
        return_url = f"{base_url}/payment/fawry/return"
        webhook_url = f"{base_url}/payment/fawry/webhook"

        item_id = "1"
        item_qty = "1"
        lang = "ar-eg" if (self.partner_id.lang or "").startswith("ar") else "en-gb"

        # 5. Calculate Express Checkout Signature Hash
        hash_string = (
            f"{merchant_code}{merchant_ref_num}{customer_profile_id}"
            f"{return_url}{item_id}{item_qty}{formatted_amount}{secret_key}"
        )
        secure_hash = hashlib.sha256(hash_string.encode('utf-8')).hexdigest()

        # 6. Payload Construction
        payload = {
            "merchantCode": merchant_code,
            "merchantRefNum": merchant_ref_num,
            "customerProfileId": customer_profile_id,
            "customerMobile": clean_mobile,
            "customerEmail": self.partner_id.email or "guest@example.com",
            "customerName": customer_name,
            "amount": amount_float,
            "currencyCode": "EGP",
            "language": lang,
            "returnUrl": return_url,
            "orderWebHookUrl": webhook_url,
            "signature": secure_hash,
            "chargeItems": [
                {
                    "itemId": item_id,
                    "description": f"Order {clean_ref or merchant_ref_num}",
                    "price": amount_float,
                    "quantity": 1,
                }
            ],
        }

        _logger.info("Fawry Request Payload (ref=%s): %s", merchant_ref_num, json.dumps(payload))

        # 7. Endpoint URL Determination
        domain = self._fawry_get_domain()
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
                raise ValidationError(error_msg)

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
                    if not redirect_url:
                        status_code = data.get('statusCode')
                        status_desc = data.get('statusDescription') or response_text
                        raise ValidationError(
                            f"Fawry Error ({status_code}): {status_desc}"
                        )
                except ValueError:
                    _logger.error(
                        "Fawry Unexpected Non-URL Response: %s", response_text
                    )
                    raise ValidationError(
                        f"Unexpected Fawry Response: {response_text}"
                    )

            if not redirect_url:
                raise ValidationError(
                    "Fawry response succeeded but no redirection URL was found."
                )

        except ValidationError:
            raise
        except Exception as e:
            raise ValidationError(f"Connection Failed: {str(e)}")

        # Store exact Fawry redirect URL and route via local controller so browser
        # receives an unmodified 303 redirect (preserving %20, +, /, ==, and # fragments).
        self.fawry_redirect_url = redirect_url
        processing_values.update({
            'api_url': f"{base_url}/payment/fawry/redirect",
            'tx_ref': merchant_ref_num,
        })
        return processing_values

    def _fawry_verify_payment_status(self, merchant_ref):
        """Query Fawry Get Payment Status V2 API to authoritatively verify orderStatus."""
        self.ensure_one()
        merchant_code = (self.provider_id.fawry_merchant_code or "").strip()
        secret_key = (self.provider_id.fawry_secret_key or "").strip()
        if not merchant_code or not secret_key or not merchant_ref:
            return None

        sig_raw = f"{merchant_code}{merchant_ref}{secret_key}"
        signature = hashlib.sha256(sig_raw.encode('utf-8')).hexdigest()
        domain = self._fawry_get_domain()
        status_url = f"https://{domain}/ECommerceWeb/Fawry/payments/status/v2"

        try:
            resp = requests.get(
                status_url,
                params={
                    'merchantCode': merchant_code,
                    'merchantRefNumber': merchant_ref,
                    'signature': signature,
                },
                timeout=10,
            )
            _logger.info("Fawry Status Check (%s): %s %s", merchant_ref, resp.status_code, resp.text)
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            _logger.warning("Fawry Status Check failed for %s: %s", merchant_ref, str(e))
        return None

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

        fawry_ref = (
            notification_data.get('referenceNumber')
            or notification_data.get('fawryRefNumber')
        )

        # 1. Match by the unique Fawry merchant ref stored on the transaction
        if merchant_ref:
            tx = self.search(
                [
                    ('provider_code', '=', 'fawry'),
                    ('fawry_merchant_ref', '=', merchant_ref),
                ],
                limit=1,
            )

        # 2. Fallback: Match by exact Odoo reference
        if not tx and merchant_ref:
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
                    if re.sub(r'[^a-zA-Z0-9]', '', pending.reference or '') == merchant_ref:
                        return pending

        # 3. Match by Provider Reference if set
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
        """Update transaction state based on Fawry return response or webhook."""
        super()._process_notification_data(notification_data)
        if self.provider_code != 'fawry':
            return

        if self.state == 'done':
            _logger.info("Fawry transaction %s already DONE; ignoring duplicate notification.", self.reference)
            return

        status_code = str(
            notification_data.get('statusCode')
            or notification_data.get('failureErrorCode')
            or ''
        )
        order_status = str(notification_data.get('orderStatus', '')).upper()
        status_desc = (
            notification_data.get('statusDescription')
            or notification_data.get('failureReason')
            or notification_data.get('statusReason')
            or ''
        )
        fawry_ref = (
            notification_data.get('referenceNumber')
            or notification_data.get('fawryRefNumber')
            or ''
        )
        merchant_ref = (
            notification_data.get('merchantRefNum')
            or notification_data.get('merchantRefNumber')
            or notification_data.get('merchantRef')
            or self.fawry_merchant_ref
        )

        if fawry_ref:
            self.provider_reference = fawry_ref

        # Authoritatively verify with Fawry Status V2 API when available
        if merchant_ref and (status_code in ['200', '2000'] or order_status in ['PAID', 'NEW', 'UNPAID']):
            verified = self._fawry_verify_payment_status(merchant_ref)
            if verified and verified.get('orderStatus'):
                order_status = str(verified.get('orderStatus')).upper()
                fawry_ref = verified.get('fawryRefNumber') or verified.get('referenceNumber') or fawry_ref
                if fawry_ref:
                    self.provider_reference = fawry_ref

        # Success Case: only mark DONE when orderStatus is PAID (or 200 with no NEW/UNPAID status)
        if order_status == 'PAID' or (status_code in ['200', '2000'] and not order_status):
            self._set_done()
            _logger.info("Fawry transaction %s marked as DONE", self.reference)

        # Pending Case (e.g. PayAtFawry reference number generated, awaiting cash payment)
        elif order_status in ['NEW', 'UNPAID']:
            self._set_pending(
                state_message=f"Awaiting Fawry payment (Reference: {fawry_ref or merchant_ref})."
            )
            _logger.info("Fawry transaction %s marked as PENDING (ref=%s)", self.reference, fawry_ref)

        # Explicit User Cancellation
        elif status_code in ['99997'] or order_status in ['CANCELED', 'CANCELLED']:
            self._set_canceled(
                state_message=status_desc or "Payment was canceled by user."
            )
            _logger.info("Fawry transaction %s CANCELED by user", self.reference)

        # Failed / Declined / Expired (Note: Fawry webhooks spell FAILED as 'FAILD')
        else:
            error_msg = status_desc or (
                f"Payment failed (code {status_code}). Please try again."
                if status_code
                else "Payment failed. Please try again."
            )
            self._set_error(error_msg)
            _logger.info(
                "Fawry transaction %s set to ERROR: %s",
                self.reference,
                error_msg,
            )