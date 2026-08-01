# -*- coding: utf-8 -*-

import base64
import logging

from odoo import _, api, models
from odoo.exceptions import ValidationError

from odoo.addons.as_payment_cash_on_delivery.controllers.main import (
    CashOnDeliveryController,
)

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Return the local COD processing route and transaction reference."""
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'cash_on_delivery':
            return res

        return {
            'api_url': CashOnDeliveryController._process_url,
            'reference': self.reference,
        }

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """Find a COD transaction by its reference."""
        tx = super()._get_tx_from_notification_data(
            provider_code, notification_data
        )
        if provider_code != 'cash_on_delivery' or len(tx) == 1:
            return tx

        reference = notification_data.get('reference')
        tx = self.search([
            ('reference', '=', reference),
            ('provider_code', '=', 'cash_on_delivery'),
        ])
        if not tx:
            raise ValidationError(
                "Cash on Delivery: "
                + _("No transaction found matching reference %s.", reference)
            )
        return tx

    def _process_notification_data(self, notification_data):
        """Process COD transaction, attach proof of payment to SO chatter, and set status."""
        super()._process_notification_data(notification_data)
        if self.provider_code != 'cash_on_delivery':
            return

        self.provider_reference = notification_data.get(
            'provider_reference', f'COD-{self.reference}'
        )
        event = notification_data.get('event')

        # 1. Attach Proof of Payment directly to Sale Order chatter if required
        if self.provider_id.require_proof_of_payment:
            proof_file = notification_data.get('proof_of_payment')
            filename = notification_data.get(
                'proof_of_payment_filename', 'Proof_of_Payment'
            )

            if proof_file:
                for order in self.sale_order_ids:
                    # FIX 1: Search for an existing attachment to prevent duplicates
                    existing_attachment = self.env['ir.attachment'].sudo().search([
                        ('res_model', '=', 'sale.order'),
                        ('res_id', '=', order.id),
                        ('name', '=', filename)
                    ], limit=1)

                    if not existing_attachment:
                        self.env['ir.attachment'].sudo().create({
                            'name': filename,
                            'type': 'binary',
                            'datas': proof_file,
                            'res_model': 'sale.order',
                            'res_id': order.id,
                            'mimetype': (
                                'application/pdf'
                                if filename.lower().endswith('.pdf')
                                else None
                            ),
                        })
                        _logger.info(
                            "Proof of payment attached to Sale Order %s", order.name
                        )

        # 2. State handling based on provider's 'state_of_payment' setting
        if event == 'done':
            _logger.info(
                "Validated Cash on Delivery transaction %s", self.reference
            )

            # ALWAYS confirm the Sales Order to reserve stock regardless of payment state choice
            for order in self.sale_order_ids:
                if order.state in ['draft', 'sent']:
                    order.action_confirm()

            # Check provider configuration for draft vs posted/done
            if self.provider_id.state_of_payment == 'done':
                self._set_done()
                if self.state == 'done' and not self.is_post_processed:
                    self._finalize_post_processing()
            else:
                # Keep state as pending so payment stays in draft mode
                self._set_pending()
                
                # Explicitly handle account.payment creation as Draft if needed
                self._create_cod_draft_payment_if_needed()
        else:
            raise ValidationError(
                "Cash on Delivery: "
                + _("Received invalid processing event: %s", event)
            )

    def _create_cod_draft_payment_if_needed(self):
        """Ensures a draft account.payment is created when state_of_payment is set to draft."""
        for tx in self:
            if tx.provider_code == 'cash_on_delivery':
                for order in tx.sale_order_ids:
                    # Dynamically build the reference using the provider's actual name
                    payment_ref = f"{order.name} - {tx.provider_id.name}"
                    
                    # Look for existing payment to avoid duplicates using the new reference
                    existing_payment = self.env['account.payment'].search([('ref', '=', payment_ref)], limit=1)
                    
                    if not existing_payment and order.amount_total > 0:
                        journal = tx.provider_id.journal_id or self.env['account.journal'].search([
                            ('type', '=', 'cash'), 
                            ('company_id', '=', order.company_id.id)
                        ], limit=1)
                        
                        if journal:
                            payment = self.env['account.payment'].create({
                                'payment_type': 'inbound',
                                'partner_type': 'customer',
                                'partner_id': order.partner_id.id,
                                'amount': order.amount_total,
                                'currency_id': order.currency_id.id,
                                'journal_id': journal.id,
                                'ref': payment_ref,
                            })
                            
                            # Link the payment directly back to this transaction
                            tx.payment_id = payment.id

                            # Use Odoo's native link generator for the model
                            payment_link = payment._get_html_link(title="Draft Payment")
                            
                            # Dynamic message using the provider's name field
                            message = _(
                                "A %(link)s has been generated for this %(provider_name)s order and is waiting for review.",
                                link=payment_link,
                                provider_name=tx.provider_id.name,
                            )
                            order.message_post(body=message)

    def _create_cod_draft_payment_if_needed_old(self):
        """Ensures a draft account.payment is created when state_of_payment is set to draft."""
        for tx in self:
            if tx.provider_code == 'cash_on_delivery':
                for order in tx.sale_order_ids:
                    # Look for existing payment to avoid duplicates
                    existing_payment = self.env['account.payment'].search([('ref', '=', f"{order.name} - COD")], limit=1)
                    
                    if not existing_payment and order.amount_total > 0:
                        journal = tx.provider_id.journal_id or self.env['account.journal'].search([
                            ('type', '=', 'cash'), 
                            ('company_id', '=', order.company_id.id)
                        ], limit=1)
                        
                        if journal:
                            payment = self.env['account.payment'].create({
                                'payment_type': 'inbound',
                                'partner_type': 'customer',
                                'partner_id': order.partner_id.id,
                                'amount': order.amount_total,
                                'currency_id': order.currency_id.id,
                                'journal_id': journal.id,
                                'ref': f"{order.name} - COD",
                            })
                            
                            # FIX 2: Link the payment directly back to this transaction
                            # This naturally bridges the Sales Order and the Account Payment
                            tx.payment_id = payment.id

    def _get_sent_message(self):
        """Use a COD-specific chatter message when the customer selects the provider."""
        message = super()._get_sent_message()
        if self.provider_code == 'cash_on_delivery':
            message = _(
                "The customer has selected %(provider_name)s and will pay when the order is "
                "delivered.",
                provider_name=self.provider_id.name,
            )
        return message