import logging
from werkzeug.urls import url_encode
from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class FawryController(http.Controller):

    @http.route(
        '/payment/fawry/return',
        type='http',
        auth='public',
        methods=['GET', 'POST'],
        csrf=False,
        save_session=True,
    )
    def fawry_return(self, **data):
        """Receives return redirect from Fawry and routes to Odoo payment status page."""
        _logger.info("=== FAWRY RETURN DATA RECEIVED ===")
        _logger.info("Params: %s", data)

        tx_sudo = None

        # 1. Primary Lookup
        try:
            tx_sudo = (
                request.env['payment.transaction']
                .sudo()
                ._get_tx_from_notification_data('fawry', data)
            )
        except ValidationError as e:
            _logger.warning("Fawry Primary Lookup Validation Error: %s", str(e))
        except Exception as e:
            _logger.error("Fawry Lookup Unexpected Error: %s", str(e))

        # 2. SESSION FALLBACK 
        if not tx_sudo:
            monitored_tx_ids = request.session.get('__payment_monitored_tx_ids__', [])
            
            if monitored_tx_ids:
                tx_sudo = request.env['payment.transaction'].sudo().browse(monitored_tx_ids[0])
            elif request.session.get('payment_tx_id'):
                tx_sudo = request.env['payment.transaction'].sudo().browse(request.session['payment_tx_id'])

        # 3. Process Status Update
        if tx_sudo and tx_sudo.exists() and tx_sudo.provider_code == 'fawry':
            try:
                tx_sudo._process_notification_data(data)
            except Exception as e:
                _logger.error("Fawry Processing Error: %s", str(e))
                if tx_sudo.state in ['draft', 'pending']:
                    tx_sudo._set_error("Payment failed or was declined. Please try again.")

            # --- NEW UX LOGIC: Redirect back to checkout on Error/Cancel ---
            if tx_sudo.state in ['error', 'cancel']:
                error_msg = tx_sudo.state_message or "Payment failed. Please try again."
                # Safely encode the message into the URL so it can be passed to the checkout page
                query_string = url_encode({'fawry_error': error_msg})
                return request.redirect(f'/shop/payment?{query_string}')
            # ---------------------------------------------------------------

        else:
            _logger.error("Fawry Return FATAL: No transaction found via URL params or Browser Session.")

        # Success fallback: Redirect to standard Odoo confirmation
        return request.redirect('/payment/status')