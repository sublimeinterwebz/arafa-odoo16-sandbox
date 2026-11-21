from odoo import models, fields, api

class ResUsers(models.Model):
    _inherit = 'res.users'

    custom_group_ids_domain = fields.Many2many('res.groups', compute='_compute_custom_group_domain')

    @api.depends('name') # Or any stable field
    def _compute_custom_group_domain(self):
        # We look up the IDs here. If they don't exist yet, it returns an empty list instead of crashing.
        xml_ids = [
            'acc_enhance.group_hide_otherinfo',
            'acc_enhance.group_allow_payments',
            'acc_enhance.group_hide_buttons',
            'acc_enhance.group_product_cost',
            'acc_enhance.group_invoice_price_user',
            'acc_enhance.group_lock_invoice_price',
            'sales_employees.group_allow_salesteams',
            'acc_enhance.group_allow_all_journals',
            'acc_enhance.group_lock_invoicelines',
            'acc_enhance.group_allow_transfers',
            'acc_enhance.group_allow_credit_notes',
            'acc_enhance.group_bypass_cn_deadline',
            'acc_enhance.group_partner_readonly_after_create',
            'acc_enhance.group_reset_invoices_draft',
            'acc_enhance.group_allow_vendor_payments',
            'acc_enhance.group_allow_so_confirm',
            'acc_enhance.group_allow_merge_contacts',
            'acc_enhance.group_hide_lots_serials',
        ]
        group_ids = []
        for xml_id in xml_ids:
            group = self.env.ref(xml_id, raise_if_not_found=False)
            if group:
                group_ids.append(group.id)
        
        for user in self:
            user.custom_group_ids_domain = [(6, 0, group_ids)]