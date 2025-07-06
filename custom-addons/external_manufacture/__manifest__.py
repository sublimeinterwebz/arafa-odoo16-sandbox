{
    'name': 'External Manufacture',
    'version': '1.0',
    'website': 'under construction',
    'summary': 'Custom Manufacture Order module',
    'author': 'Sherif Arafa',
    'depends': ['product','stock','acc_enhance','mrp', 'pa_extension'],
    'data': [
        'views/manufacture_order.xml','security/ir.model.access.csv','data/ir_sequence_data.xml',
        'views/stock_picking.xml','views/res_config_settings.xml',
    ],
    'installable': True,
    'application': False,
}

