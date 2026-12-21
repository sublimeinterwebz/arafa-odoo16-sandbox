{
    'name': 'Accounting Enhancements',
    'author':'Sherif Arafa',
    'website':'Under Construction',
    'summary':'Odoo 16 Customization',
    'version': '1.0',
    'summary': 'Adds running Sum field',
    'depends': ['account','purchase','pa_extension','om_account_accountant','stock_enhance', 'base'],
    'data': [
        'security/security.xml', 'security/ir.model.access.csv', 'views/acc_extension.xml', 'security/purchase_order_line_grouped_security.xml', 
        'security/partner_date_filter_security.xml', 'views/account_move_line_views.xml', 'security/user_discount_config_rules.xml', 
        'views/account_move_views.xml', 'views/partner_date_filter.xml', 'views/product_product.xml', 
        'views/product_template.xml', 'reports/barcode_reports.xml', 'data/barcode_label_size_data.xml', 'views/barcode_label_size.xml', 'reports/barcode_zebra_reports.xml', 'reports/receipt_escpos_reports.xml', 'views/product_attribute_value.xml',
        'reports/account_move_reports.xml', 'views/account_payment_register.xml', 'views/res_users.xml',
        'reports/product_label.xml', 'views/sale_order.xml', 'views/account_cashoh.xml',
        'views/stock_move_line.xml','views/stock_picking.xml','views/account_invoice_report.xml',
        'views/product_pricelist.xml','security/allowed_pricelists_security.xml',
        'views/account_payment.xml','views/res_partner.xml','views/sales_menu_item.xml','views/account_journal.xml',
        'reports/account_payment_reports.xml','views/stock_picking_type.xml','views/stock_quant.xml', 
        'views/product_template_attribute_value.xml','reports/receipt_report.xml','views/settings_view.xml','views/stock_return_picking.xml',
        'views/account_move_reversal.xml','views/purchase_order.xml','views/purchase_order_import_wizard.xml','security/custom_access_rights.xml',
        'views/balance_sheet.xml','views/profit_loss.xml','views/gl.xml','data/polines_menu_item.xml'
    ],
    #'post_init_hook': 'disable_account_move_rule',
    'installable': True,
    'application': False,
    'assets': {
        'web.assets_backend': [ 
            'acc_enhance/static/src/scss/style.scss',
            'acc_enhance/static/src/js/qz_direct_print.js',
            'acc_enhance/static/src/xml/qz_printer_systray.xml',
        ],
    },

}
