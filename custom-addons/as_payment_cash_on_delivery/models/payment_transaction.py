# -*- coding: utf-8 -*-

import logging

from odoo import _, models
from odoo.exceptions import ValidationError

from odoo.addons.as_payment_cash_on_delivery.controllers.main import CashOnDeliveryController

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
        tx = super()._get_tx_from_notification_data(provider_code, notification_data)
        if provider_code != 'cash_on_delivery' or len(tx) == 1:
            return tx

        reference = notification_data.get('reference')
        tx = self.search([
            ('reference', '=', reference),
            ('provider_code', '=', 'cash_on_delivery'),
        ])
        if not tx:
            raise ValidationError(
                "Cash on Delivery: " + _("No transaction found matching reference %s.", reference)
            )
        return tx

    def _process_notification_data(self, notification_data):
        """Mark COD transactions as paid and create the accounting payment."""
        super()._process_notification_data(notification_data)
        if self.provider_code != 'cash_on_delivery':
            return

        self.provider_reference = notification_data.get(
            'provider_reference', f'COD-{self.reference}'
        )
        event = notification_data.get('event')

        if event == 'done':
            _logger.info(
                "validated Cash on Delivery transaction with reference %s: set as done",
                self.reference,
            )
            self._set_done()
            if self.state == 'done' and not self.is_post_processed:
                self._finalize_post_processing()
        else:
            raise ValidationError(
                "Cash on Delivery: " + _("Received invalid processing event: %s", event)
            )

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
