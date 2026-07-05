# -*- coding: utf-8 -*-

import logging
import pprint

from werkzeug.exceptions import Forbidden, NotFound

from odoo import http
from odoo.http import request

from odoo.addons.payment.controllers.post_processing import PaymentPostProcessing

_logger = logging.getLogger(__name__)


class CashOnDeliveryController(http.Controller):
    _process_url = '/payment/cash_on_delivery/process'

    @http.route(_process_url, type='http', auth='public', methods=['POST'])
    def cash_on_delivery_process_transaction(self, **post):
        _logger.info("Handling Cash on Delivery processing with data:\n%s", pprint.pformat(post))

        reference = post.get('reference')
        if not reference:
            raise NotFound()

        tx_sudo = request.env['payment.transaction'].sudo().search([
            ('reference', '=', reference),
            ('provider_code', '=', 'cash_on_delivery'),
        ], limit=1)
        if not tx_sudo:
            raise NotFound()

        monitored_tx_ids = request.session.get(PaymentPostProcessing.MONITORED_TX_IDS_KEY, [])
        if tx_sudo.id not in monitored_tx_ids:
            _logger.warning(
                "Rejected Cash on Delivery processing for transaction %s outside its checkout "
                "session.",
                reference,
            )
            raise Forbidden()

        request.env['payment.transaction'].sudo()._handle_notification_data(
            'cash_on_delivery',
            {'reference': reference, 'event': 'done'},
        )
        return request.redirect('/payment/status')
