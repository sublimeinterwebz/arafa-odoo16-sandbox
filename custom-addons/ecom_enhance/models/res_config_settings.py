from odoo import fields, models, api

class ResCompany(models.Model):
    _inherit = 'res.company'

    order_notification_emails = fields.Char(
        string="Order Notification Emails",
        help="Comma-separated email addresses for order alerts."
    )

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # UI-facing Many2many field
    allowed_country_ids = fields.Many2many(
        'res.country', 
        string="Allowed Countries"
    )
    
    # Default Country field (works natively with config_parameter)
    website_default_country_id = fields.Many2one(
        'res.country', 
        string="Default Country", 
        config_parameter='website.website_default_country_id'
    )

    order_notification_emails = fields.Char(
        related='company_id.order_notification_emails',
        readonly=False,
        string="Order Notification Emails",
        help="Comma-separated list of email addresses to notify when an order is confirmed."
    )

    def set_values(self):
        """Saves values to ir.config_parameter on Save."""
        super(ResConfigSettings, self).set_values()
        
        # Format the IDs back to your custom comma-separated string (e.g., "67,14")
        country_ids_str = ",".join(str(cid) for cid in self.allowed_country_ids.ids)
        
        # Save to the EXACT key your website frontend is reading
        self.env['ir.config_parameter'].sudo().set_param(
            'website.allowed_country_ids_str', 
            country_ids_str
        )

    @api.model
    def get_values(self):
        """Loads values back into the UI when Settings page is opened."""
        res = super(ResConfigSettings, self).get_values()
        
        # Read the comma-separated string from the database parameter
        stored_countries = self.env['ir.config_parameter'].sudo().get_param('website.allowed_country_ids_str')
        
        if stored_countries:
            try:
                # Parse "67,14" back into integer IDs: [67, 14]
                country_ids = [int(i) for i in stored_countries.split(',') if i.strip()]
                res.update(
                    allowed_country_ids=[(6, 0, country_ids)]
                )
            except ValueError:
                pass  # Fallback gracefully if format is somehow corrupted
                
        return res