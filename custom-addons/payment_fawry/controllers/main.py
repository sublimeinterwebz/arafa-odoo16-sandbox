from odoo import http
from odoo.http import request

class FawryController(http.Controller):
    @http.route(['/payment/fawry/return'], type='http', auth='public', methods=['POST'], csrf=False)
    def fawry_return(self, **post):
        # Notify Odoo's framework that a payment update has arrived
        request.env['payment.transaction'].sudo()._handle_notification_data('fawry', post)
        # Redirect the user to the Odoo "Thank You" page
        return request.redirect('/payment/status')
    