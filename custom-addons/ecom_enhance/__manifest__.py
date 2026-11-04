{
    'name': 'Ecommerce Enhancements',
    'author': 'Sherif Arafa',
    'website': 'Under Construction',
    'version': '1.0',
    'summary': 'Adds More features to the e-commerce module',
    'depends': ['account', 'website_sale', 'pa_extension', 'om_account_accountant', 'base', 'website', 'product','acc_enhance','sale_loyalty'],
    'data': [
        'security/ir.model.access.csv','views/product_product.xml','views/templates.xml',
        'views/res_config_settings_views.xml','views/product_template.xml','views/sale_order.xml',
        'views/custom_carousel.xml',
    ],
    'installable': True,
    'application': False,
    'assets': {
        'web.assets_frontend': [
            'ecom_enhance/static/src/js/sample_button.js','ecom_enhance/static/src/js/image_compressor.js',
            'ecom_enhance/static/src/js/variant_carousel.js',
        ],
    },
}