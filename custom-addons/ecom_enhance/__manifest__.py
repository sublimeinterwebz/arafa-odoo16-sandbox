{
    'name': 'Ecommerce Enhancements',
    'author': 'Sherif Arafa',
    'website': 'Under Construction',
    'version': '1.4',
    'summary': 'Adds More features to the e-commerce module, including automated product variant image import from URLs',
    'depends': ['account', 'website_sale', 'website_sale_stock', 'pa_extension', 'om_account_accountant', 'base', 'website', 'product', 'acc_enhance', 'sale_loyalty'],
    'data': [
        'security/ir.model.access.csv',
        'data/mail_template.xml',
        'data/shipping_slip_report.xml',
        'data/ir_cron_data.xml',
        'views/product_product.xml',
        'views/product_image_import_wizard_views.xml',
        'views/templates.xml',
        'views/res_config_settings_views.xml',
        'views/product_template.xml',
        'views/product_template_attribute_value.xml',
        'views/sale_order.xml',
        'views/custom_carousel.xml',
    ],
    'installable': True,
    'application': False,
    'assets': {
        'web.assets_frontend': [
            'ecom_enhance/static/src/js/sample_button.js',
            'ecom_enhance/static/src/js/variant_carousel.js',
            'ecom_enhance/static/src/css/chatter_fix.css',
        ],
        'web.assets_backend': [
            'ecom_enhance/static/src/js/image_compressor.js',
        ],
    },
}