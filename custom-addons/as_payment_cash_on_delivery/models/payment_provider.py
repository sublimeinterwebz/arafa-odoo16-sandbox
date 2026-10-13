# -*- coding: utf-8 -*-

from odoo import api, fields, models


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    # === MODIFIED: Added readonly=False ===
    code = fields.Selection(
        selection_add=[
            ('cash_on_delivery', "Cash on Delivery"),
            ('ipn', "Instant Transfer (IPN)"),
        ],
        ondelete={
            'cash_on_delivery': 'set default',
            'ipn': 'set default',
        },
        readonly=False,  # <--- FORCES ORM TO ALLOW EDITING SAVED RECORDS
    )

    require_proof_of_payment = fields.Boolean(
        string='Require Proof of Payment',
        help='If enabled, the customer will be required to upload a proof of payment '
             'document when confirming the order.',
        default=False,
    )

    state_of_payment = fields.Selection(
        selection=[('draft', 'Draft'), ('done', 'Posted'),],
        required=True,
        default='done',
        help='State of the created Payment upon successful completion of the checkout process.'
             'If set to "Draft", the Payment will be created in draft state and '
             'will need to be manually posted. If set to "Posted", the Payment will '
             'be created in posted state.',
        string='State of created Payment',
    )

    @api.depends('code')
    def _compute_view_configuration_fields(self):
        """Hide online-provider configuration that is not relevant for COD."""
        super()._compute_view_configuration_fields()
        self.filtered(lambda p: p.code == 'cash_on_delivery').update({
            'show_credentials_page': False,
            'show_allow_tokenization': False,
            'show_allow_express_checkout': False,
            'show_payment_icon_ids': False,
            'show_pending_msg': False,
        })

    def _compute_feature_support_fields(self):
        """COD and IPN are registered immediately and do not use manual capture."""
        super()._compute_feature_support_fields()
        
        # === MODIFIED: Include 'ipn' along with 'cash_on_delivery' ===
        self.filtered(lambda p: p.code in ('cash_on_delivery', 'ipn')).update({
            'support_manual_capture': False,
            'support_tokenization': False,
            'support_express_checkout': False,
            'support_refund': None,
            'support_fees': False,
        })

    @api.depends('code', 'state', 'company_id')
    def _compute_journal_id(self):
        """Fallback to a cash journal for COD when no bank journal is available."""
        super()._compute_journal_id()
        cod_providers = self.filtered(
            lambda p: p.code == 'cash_on_delivery'
            and p.state in ('enabled', 'test')
            and not p.journal_id
        )
        for provider in cod_providers:
            provider.journal_id = self.env['account.journal'].search([
                ('company_id', '=', provider.company_id.id),
                ('type', 'in', ('bank', 'cash')),
            ], limit=1)
            if provider.id:
                provider._ensure_payment_method_line()

    @api.model
    def _get_compatible_providers(self, *args, sale_order_id=None, **kwargs):
        """Limit COD and IPN to non-service sale orders in website checkout/payment flows."""
        providers = super()._get_compatible_providers(
            *args, sale_order_id=sale_order_id, **kwargs
        )
        
        # === MODIFIED: Filter for both provider codes ===
        custom_providers = providers.filtered(lambda p: p.code in ('cash_on_delivery', 'ipn'))
        if not custom_providers:
            return providers

        order = self.env['sale.order'].sudo()
        if sale_order_id:
            order = order.browse(sale_order_id).exists()
        if not order or order.only_services:
            providers -= custom_providers

        return providers
