# -*- coding: utf-8 -*-

import base64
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
                "Rejected Cash on Delivery processing for transaction %s outside session.",
                reference,
            )
            raise Forbidden()

        request.env['payment.transaction'].sudo()._handle_notification_data(
            'cash_on_delivery',
            {'reference': reference, 'event': 'done'},
        )
        return request.redirect('/payment/status')

    @http.route('/shop/payment/upload_proof_ajax', type='json', auth='public', website=True, csrf=False)
    def upload_proof_ajax(self, file_name, file_content, **kwargs):
        """Asynchronously attach payment receipt directly to current cart (Sale Order chatter)"""
        try:
            order = request.website.sale_get_order()
            if not order:
                return {'success': False, 'error': 'No active sale order found.'}

            # Strip base64 metadata header if present
            if ',' in file_content:
                file_content = file_content.split(',')[1]

            attachment = request.env['ir.attachment'].sudo().create({
                'name': file_name or 'Payment_Proof',
                'type': 'binary',
                'datas': file_content,
                'res_model': 'sale.order',
                'res_id': order.id,
                'mimetype': 'application/pdf' if file_name.lower().endswith('.pdf') else None,
            })
            
            _logger.info("Attached proof of payment %s (ID: %s) to Sale Order %s", file_name, attachment.id, order.name)
            return {'success': True, 'attachment_id': attachment.id}

        except Exception as e:
            _logger.error("Failed to process payment proof upload: %s", str(e))
            return {'success': False, 'error': str(e)}