# -*- coding: utf-8 -*-
{
    'name': 'Cash on Delivery',
    'version': '16.0.1.1.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 360,
    'summary': 'Cash on Delivery for Odoo eCommerce checkout.',
    'description': """
Cash on Delivery payment provider for Odoo eCommerce checkout.

This module lets customers confirm eligible website orders and pay when the
order is delivered. It does not require an activation key, does not call an
external payment service, and does not transmit customer data outside Odoo.
    """,
    'author': 'Advanced Solutions',
    'website': 'https://advanced-sol.com/',
    'support': 'info@advanced-sol.com',
    'depends': ['payment', 'account_payment', 'website_sale'],
    'data': [
        'views/as_payment_cash_on_delivery_templates.xml',
        'views/payment_provider_views.xml',
        'data/payment_provider_data.xml',
        'views/checkout_templates.xml',
    ],
    'images': ['static/description/banner.png'],
    'application': False,
    'installable': True,
    'license': 'LGPL-3',
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
}
