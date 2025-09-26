from odoo import api, SUPERUSER_ID

def disable_account_move_rule(cr, registry):
    env = api.Environment(cr, SUPERUSER_ID, {})
    rule = env.ref("account.account_move_see_all", raise_if_not_found=False)
    if rule and rule.active:
        rule.active = False
