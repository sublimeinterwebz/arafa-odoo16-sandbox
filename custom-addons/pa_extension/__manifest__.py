{
    'name': 'Product Attribute Extension',
    'author':'Sherif Arafa',
    'website':'Under Construction',
    'summary':'Odoo 16 Customization',
    'version': '1.0',
    'summary': 'Adds a Quantifiable field to Product Attribute',
    'depends': ['product', 'sale', 'stock'],
    'data': [
        'views/pa_extension.xml', 'views/pa_ext_reports.xml',# 'views/stock.xml', 
        'views/product_attribute.xml', 'views/sale_order.xml', 'reports/sale_order_report.xml',
    ],
    'installable': True,
    'application': False,
}
