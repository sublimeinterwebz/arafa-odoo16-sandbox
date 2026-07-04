{
    'name': 'Stock Enhancements',
    'author':'Sherif Arafa',
    'website':'Under Construction',
    'summary':'Odoo 16 Customization',
    'version': '1.0',
    'summary': 'Adds enhancements to stock move for unique serial numbers',
    'depends': ['stock','invoice_stock_move','product','pa_extension','stock_account','mrp'],
    'data': [
        'views/stock_extension.xml', 'views/stock_picking.xml', 'views/account_move.xml', 
        'views/settings_view.xml', 'views/stock_quant.xml', 'views/product_template.xml', 
        'views/stock_move.xml','security/access_rights.xml','views/attribute_value_views.xml',
        'reports/barcode_reports.xml','data/sequence.xml','security/ir.model.access.csv',
        'wizard/product_image_wizard_view.xml','views/stock_lot.xml','views/stock.xml',
    ],
    'installable': True,
    'application': False,
    'assets': {
        'web.assets_backend': [
            'stock_enhance/static/src/css/custom_styles.css', 'stock_enhance/static/src/js/image_upload.js',
        ],
    }

}
