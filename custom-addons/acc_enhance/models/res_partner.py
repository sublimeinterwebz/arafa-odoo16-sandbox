from odoo import models, api, fields, _
from odoo.exceptions import ValidationError
import re
from odoo.tools import html_escape
from odoo.exceptions import UserError

PHONE_RE = re.compile(r'^[+\d][\d\s\-()]{4,}$')

class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_vendor = fields.Boolean(string='Vendor', store=True, readonly=False )
    
    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Allow searching by name, mobile, or phone."""
        args = args or []
        domain = []
        if name:
            domain = ['|', '|',
                      ('name', operator, name),
                      ('mobile', operator, name),
                      ('phone', operator, name)]
        partners = self.search(domain + args, limit=limit)
        return partners.name_get()

    @api.model
    def name_create(self, name):
        """Create a new partner with the typed number as mobile if it looks like one."""
        vals = {'name': name}

        # if the entered text looks like a number, store it in 'mobile'
        if name.isdigit() or name.replace('+', '').isdigit():
            # Note: 'name' is usually required in res.partner, 
            # so providing a fallback like the name itself is safer than empty string
            vals = {'name': name, 'mobile': name}

        # self.create(vals) returns a recordset
        partner = self.create(vals)
        
        # name_get()[0] returns the tuple (id, "display_name")
        return partner.name_get()[0]
    
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)

        # Check if the context contains a default_name (typed in Many2one)
        typed = self._context.get('default_name', '').strip()

        if typed and PHONE_RE.match(typed):
            # If it looks like a phone number, put it in mobile
            res['mobile'] = typed
            # leave name empty so cursor focuses there
            if 'name' in fields_list:
                res['name'] = ''

        return res

    mobile = fields.Char(string='Mobile')

    _sql_constraints = [
        ('mobile_unique', 'unique(mobile)', 'The mobile number must be unique!'),
    ]

    @api.constrains('mobile')
    def _check_mobile_constraints(self):
        pattern = re.compile(r'^(010|011|012|015)\d{8}$')
        for partner in self:
            if partner.mobile:
                # Check format
                if not pattern.match(partner.mobile):
                    raise ValidationError(
                        "Mobile number must be 11 digits and start with 010, 011, 012, or 015."
                    )
                # Check uniqueness
                existing = self.search([('mobile', '=', partner.mobile), ('id', '!=', partner.id)])
                if existing:
                    raise ValidationError(
                        f"The mobile number {partner.mobile} is already used by another partner."
                    )
                
    whatsapp_url = fields.Char(compute='_compute_whatsapp_url')

    @api.depends('mobile', 'name')
    def _compute_whatsapp_url(self):
        for record in self:
            if record.mobile:
                # Remove spaces/dashes
                clean_mobile = "".join(filter(str.isdigit, record.mobile))
                # Add country code for Egypt if missing
                phone = clean_mobile if clean_mobile.startswith('2') else f"2{clean_mobile}"
                # Set the URL
                record.whatsapp_url = f"https://wa.me/{phone}?text=Hello%20{record.name},"
            else:
                record.whatsapp_url = False

    def action_open_whatsapp(self):
        self.ensure_one()
        if self.whatsapp_url:
            return {
                'type': 'ir.actions.act_url',
                'url': self.whatsapp_url,
                'target': 'self', # 'self' opens in the current tab, bypassing the iPhone pop-up blocker
            }

    def open_whatsapp(self):
        self.ensure_one()  # Ensures the button works for one contact at a time
        if self.mobile:
            # Remove any non-numerical characters (spaces, dashes, etc.)
            clean_mobile = "".join(filter(str.isdigit, self.mobile))
            
            # Build the URL. Note: we assume Egypt (+2) based on your original code.
            # If the number already starts with '2', we avoid double-adding it.
            phone_number = clean_mobile if clean_mobile.startswith('2') else f"2{clean_mobile}"
            
            url = f"https://wa.me/{phone_number}?text=Hello%20{self.name},"
            
            return {
                'type': 'ir.actions.act_url',
                'url': url,
                'target': 'new',
            }
        else:
            # Optional: Show a notification if the mobile is missing
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Missing Mobile Number',
                    'message': 'Please provide a mobile number to open WhatsApp.',
                    'sticky': False,
                }
            }
        
    @api.model
    def _search123(self, args, offset=0, limit=None, order=None, count=False, access_rights_uid=None):
        """
        Intercepts all searches for partners.
        If the user is not an Accounting Advisor, we inject a filter
        to hide vendors from the results.
        """
        # 1. Check if the current user is NOT an Accounting Manager (Advisor)
        # 2. Ensure we aren't in 'sudo' mode (which should see everything)
        if not self.env.user.has_group('account.group_account_manager') and not self.env.su:
            # Append the domain to hide vendors
            args = [('is_vendor', '=', False)] + list(args)
            
        return super(ResPartner, self)._search(args, offset=offset, limit=limit, order=order, count=count, access_rights_uid=access_rights_uid)
    
    @api.model
    def _search(self, args, offset=0, limit=None, order=None, count=False, access_rights_uid=None):
        """
        Intercepts all searches for partners.
        If the user is not an Accounting Advisor AND doesn't have the vendor payments group,
        we inject a filter to hide vendors from the results.
        """
        # 1. Define who IS allowed to see vendors
        is_manager = self.env.user.has_group('account.group_account_manager')
        has_vendor_access = self.env.user.has_group('acc_enhance.group_allow_vendor_payments')
        
        # 2. If the user doesn't have either privilege AND isn't superuser, hide vendors
        if not (is_manager or has_vendor_access) and not self.env.su:
            # Append the domain to hide vendors
            args = [('is_vendor', '=', False)] + list(args)
            
        return super(ResPartner, self)._search(
            args, offset=offset, limit=limit, order=order, 
            count=count, access_rights_uid=access_rights_uid
        )
    
    def write(self, vals):
        restricted_group = 'acc_enhance.group_partner_readonly_after_create'
        
        # 1. Check if the current user belongs to the restricted group
        if self.env.user.has_group(restricted_group):
            for record in self:
                # EXEMPTION: Skip checks if the user is modifying their own partner record
                if record.id == self.env.user.partner_id.id:
                    continue
                    
                if record.create_date:
                    # 2. Calculate how much time has passed since creation
                    time_since_creation = fields.Datetime.now() - record.create_date
                    
                    # 3. If more than 100 seconds have passed, block the edit
                    if time_since_creation.total_seconds() > 100:
                        raise UserError(_(
                            "Security Policy: Modifying existing records is restricted."
                        ))
                    
                # Exclude Managers from the mobile requirement
                if not self.env.user.has_group('account.group_account_manager'):        
                    if not record.mobile:
                        raise UserError(_(
                            "Security Policy: You must set a mobile number before saving this record."
                        ))
        
        return super(ResPartner, self).write(vals)
    
    def writen(self, vals):
        restricted_group = 'acc_enhance.group_partner_readonly_after_create'
        
        # 1. Check if the current user belongs to the restricted group
        if self.env.user.has_group(restricted_group):
            for record in self:
                if record.create_date:
                    # 2. Calculate how much time has passed since creation
                    time_since_creation = fields.Datetime.now() - record.create_date
                    
                    # 3. If more than 5 minutes (300 seconds) have passed, block the edit
                    if time_since_creation.total_seconds() > 100:
                        raise UserError(_(
                            "Security Policy: Modifying existing records is restricted. "
                        ))
                    
                if not self.env.user.has_group('account.group_account_manager'):        
                    if not record.mobile:
                        raise UserError(_(
                            "Security Policy: You must set a mobile number before saving this record."
                        ))
        
        return super(ResPartner, self).write(vals)

    def unlink(self):
        # 'base.group_system' is the Odoo technical ID for the Settings group
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_(
                "Security Policy: You do not have permission to delete customer records. "
                "Only administrators with 'Settings' access can perform deletions."
            ))
        
        # If they DO have the group, proceed with the normal deletion
        return super(ResPartner, self).unlink()