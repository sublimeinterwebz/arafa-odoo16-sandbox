# -*- coding: utf-8 -*-
{
    'name': 'Restrict Data Export',
    'version': '16.0.1.0.0',
    'summary': 'Hides the Export option from the Action menu for non-authorized users',
    'category': 'Security',
    'author': 'Sherif Arafa',
    'depends': ['base', 'web', 'acc_enhance'
    ],
    'data': [
        'security/groups.xml','security/ir.model.access.csv',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}