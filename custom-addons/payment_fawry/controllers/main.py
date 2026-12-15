import logging
from psycopg2 import OperationalError
from werkzeug.urls import url_encode
from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError
from odoo.addons.payment.controllers.post_processing import PaymentPostProcessing

_logger = logging.getLogger(__name__)


class FawryController(http.Controller):

    def _extract_fawry_data(self, **data):
        """Merge URL/form parameters with JSON body if Fawry sends a JSON payload."""
        merged = dict(data)
        try:
            json_data = request.httprequest.get_json(silent=True)
            if isinstance(json_data, dict):
                merged.update(json_data)
        except Exception:
            pass
        return merged

    def _find_and_process_tx(self, payload):
        """Locate the Fawry transaction from payload or session and update its state."""
        tx_sudo = None

        # 1. Primary Lookup from Fawry params
        try:
            tx_sudo = (
                request.env['payment.transaction']
                .sudo()
                ._get_tx_from_notification_data('fawry', payload)
            )
        except OperationalError:
            raise
        except ValidationError as e:
            _logger.warning("Fawry Primary Lookup Validation Error: %s", str(e))
        except Exception as e:
            _logger.error("Fawry Lookup Unexpected Error: %s", str(e))

        # 2. Session Fallback
        if not tx_sudo:
            monitored_tx_ids = request.session.get('__payment_monitored_tx_ids__', [])
            if monitored_tx_ids:
                tx_sudo = request.env['payment.transaction'].sudo().browse(monitored_tx_ids[-1])
            elif request.session.get('payment_tx_id'):
                tx_sudo = request.env['payment.transaction'].sudo().browse(request.session['payment_tx_id'])

        # 3. Process Status Update
        if tx_sudo and tx_sudo.exists() and tx_sudo.provider_code == 'fawry':
            try:
                with request.env.cr.savepoint():
                    tx_sudo._process_notification_data(payload)
            except OperationalError:
                raise
            except Exception as e:
                _logger.error("Fawry Processing Error: %s", str(e))
                if tx_sudo.state in ['draft', 'pending']:
                    tx_sudo._set_error("Payment failed or was declined. Please try again.")
            return tx_sudo

        _logger.error("Fawry Return FATAL: No transaction found via URL params or Browser Session.")
        return None

    @http.route(
        '/payment/fawry/redirect',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False,
    )
    def fawry_redirect(self, ref=None, **kwargs):
        """Issue an unmodified 303 redirect to the exact Fawry checkout URL."""
        if ref:
            tx_sudo = request.env['payment.transaction'].sudo().search(
                [('provider_code', '=', 'fawry'), ('fawry_merchant_ref', '=', ref)],
                limit=1,
            )
            if tx_sudo and tx_sudo.fawry_redirect_url:
                return request.redirect(tx_sudo.fawry_redirect_url, local=False)
        _logger.error("Fawry Redirect Error: Missing or unknown ref=%s", ref)
        return request.redirect('/shop/payment?fawry_error=Unable+to+start+Fawry+checkout')

    @http.route(
        '/payment/fawry/return',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False,
        save_session=True,
    )
    def fawry_return_get(self, **data):
        """Receives GET return from Fawry, finalizes verified transactions, and redirects straight to confirmation."""
        payload = self._extract_fawry_data(**data)
        _logger.info("=== FAWRY RETURN (GET) RECEIVED === Params: %s", payload)

        tx_sudo = self._find_and_process_tx(payload)
        if tx_sudo:
            if tx_sudo.state in ['error', 'cancel']:
                error_msg = tx_sudo.state_message or "Payment failed. Please try again."
                query_string = url_encode({'fawry_error': error_msg})
                return request.redirect(f'/shop/payment?{query_string}')

            if tx_sudo.state in ['done', 'pending']:
                if not tx_sudo.is_post_processed:
                    try:
                        with request.env.cr.savepoint():
                            tx_sudo._finalize_post_processing()
                    except OperationalError:
                        raise
                    except Exception as e:
                        _logger.exception("Fawry Post-Processing Error for %s: %s", tx_sudo.reference, str(e))

                PaymentPostProcessing.remove_transactions(tx_sudo)

                if getattr(tx_sudo, 'sale_order_ids', False):
                    order = tx_sudo.sale_order_ids[0]
                    request.session['sale_last_order_id'] = order.id
                    request.session.pop('sale_order_id', None)
                    request.session.pop('website_sale_cart_quantity', None)
                    _logger.info(
                        "Fawry Return redirecting to /shop/confirmation (order=%s, order_state=%s, tx_state=%s, post_processed=%s)",
                        order.name, order.state, tx_sudo.state, tx_sudo.is_post_processed,
                    )
                    return request.redirect('/shop/confirmation')

                return request.redirect(tx_sudo.landing_route or '/payment/status')

            PaymentPostProcessing.monitor_transactions(tx_sudo)

        return request.redirect('/payment/status')

    @http.route(
        '/payment/fawry/return',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
        save_session=False,
    )
    def fawry_return_post(self, **data):
        """Receives cross-site POST return without wiping SameSite=Lax session cookie, then bounces via GET."""
        payload = self._extract_fawry_data(**data)
        _logger.info("=== FAWRY RETURN (POST) RECEIVED === Params: %s", payload)

        tx_sudo = self._find_and_process_tx(payload)
        if tx_sudo:
            if tx_sudo.state in ['error', 'cancel']:
                error_msg = tx_sudo.state_message or "Payment failed. Please try again."
                query_string = url_encode({'fawry_error': error_msg})
                return request.redirect(f'/shop/payment?{query_string}')

            ref = tx_sudo.fawry_merchant_ref or tx_sudo.reference
            query_string = url_encode({'merchantRefNumber': ref})
            return request.redirect(f'/payment/fawry/return?{query_string}')

        return request.redirect('/payment/status')

    @http.route(
        '/payment/fawry/webhook',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
        save_session=False,
    )
    def fawry_webhook(self, **data):
        """Receives server-to-server webhook notifications from Fawry."""
        payload = self._extract_fawry_data(**data)
        _logger.info("=== FAWRY WEBHOOK RECEIVED === Payload: %s", payload)

        try:
            tx_sudo = (
                request.env['payment.transaction']
                .sudo()
                ._get_tx_from_notification_data('fawry', payload)
            )
            if tx_sudo and tx_sudo.exists() and tx_sudo.provider_code == 'fawry':
                with request.env.cr.savepoint():
                    tx_sudo._process_notification_data(payload)
                return request.make_json_response({'status': 'ok'}, status=200)
        except OperationalError:
            raise
        except Exception as e:
            _logger.error("Fawry Webhook Error: %s", str(e))

        return request.make_json_response({'status': 'ignored'}, status=200)