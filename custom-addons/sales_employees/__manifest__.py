{
    'name': 'Sales Teams Members Employees',
    'author':'Sherif Arafa',
    'website':'Under Construction',
    'summary':'Odoo 16 Customization',
    'version': '1.0',
    'summary': 'Transforms SalesTeam Members to employees instead of users',
    'depends': ['account','acc_enhance','crm','om_account_accountant','hr'],
    'data': [
        'views/crm_team.xml','views/crm_team_member.xml','views/account_move.xml',
    ],
    'installable': True,
    'application': False,
    'assets': {
        'web.assets_backend': [
            #'acc_enhance/static/src/xml/account_discount_totals.xml',
            #'acc_enhance/static/src/js/account_discount_totals.js',
        ],
    },

}
