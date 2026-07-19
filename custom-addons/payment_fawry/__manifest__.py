{
    'name': 'Fawry Payment Provider',
    'version': '16.0.1.0.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 350,
    'summary': 'A custom payment provider for the Fawry Egyptian Gateway.',
    'depends': ['payment'],
    'data': [
        'security/ir.model.access.csv',
        'views/payment_fawry_templates.xml',
        'views/payment_provider_views.xml',
        'data/payment_provider_data.xml',
    ],
    'application': True,
    #'post_init_hook': 'post_init_hook',
    #'uninstall_hook': 'uninstall_hook', 
    'license': 'LGPL-3',
}