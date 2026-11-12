from odoo import models, fields, api
from collections import defaultdict
import base64
import logging

_logger = logging.getLogger(__name__)

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    transaction_count = fields.Integer(
        string="Transaction Count", 
        compute='_compute_transaction_count'
    )

    @api.depends('transaction_ids')
    def _compute_transaction_count(self):
        for order in self:
            order.transaction_count = len(order.transaction_ids)

    def action_view_payment_transactions(self):
        self.ensure_one()
        action = {
            'name': 'Payment Transactions',
            'type': 'ir.actions.act_window',
            'res_model': 'payment.transaction',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.transaction_ids.ids)],
            'context': {'create': False},
        }
        # If there is exactly 1 transaction, open its form view directly
        if self.transaction_count == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.transaction_ids.id
            
        return action



    def _discountable_order(self, reward):
        self.ensure_one()
        assert reward.discount_applicability == 'order'

        discountable = 0
        discountable_per_tax = defaultdict(int)
        lines = self.order_line if reward.program_id.is_payment_program else (self.order_line - self._get_no_effect_on_threshold_lines())
        
        for line in lines:
            if not line.product_uom_qty or not line.price_unit:
                continue
            
            # 1. Scale the tax quantity by your custom 'tq' field so taxes match your subtotal
            effective_qty = line.product_uom_qty * (line.tq or 1.0)
            
            discounted_price_unit = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            tax_data = line.tax_id.compute_all(
                discounted_price_unit,
                quantity=effective_qty,
                product=line.product_id,
                partner=line.order_partner_id,
            )
            
            taxes = line.tax_id.filtered(lambda t: t.amount_type != 'fixed')
            discountable += tax_data['total_excluded'] + sum(
                tax['amount'] for tax in tax_data['taxes']
                if (
                    tax['id'] in taxes.ids
                    or (tax['group'] and tax['group'] in taxes)
                )
            )
            
            # 2. Use your custom price_subtotal which includes tq
            line_price = line.price_subtotal
            
            discountable_per_tax[taxes] += line_price - sum(
                tax['amount'] for tax in tax_data['taxes']
                if (
                    tax['price_include']
                    and tax['id'] not in taxes.ids
                    and (not tax['group'] or tax['group'] not in taxes)
                )
            )
            
        return discountable, discountable_per_tax

    def _discountable_specific(self, reward):
        # If your specific product discounts also need to respect tq, 
        # ensure remaining_amount_per_line uses line.price_total (which relies on price_subtotal)
        discountable, discountable_per_tax = super()._discountable_specific(reward)
        return discountable, discountable_per_tax


    def _action_confirm(self):
        res = super()._action_confirm()
        for order in self:
            try:
                company_emails = order.company_id.order_notification_emails
                if not company_emails:
                    continue

                template = self.env.ref('ecom_enhance.mail_template_sale_order_admin_notification', raise_if_not_found=False)
                if not template:
                    continue

                attachment_ids = []
                try:
                    # Generate true PDF via Odoo's QWeb report engine using the exact XML ID
                    pdf_content, _ = self.env['ir.actions.report']._render_qweb_pdf(
                        'ecom_enhance.action_report_shipping_slip', [order.id]
                    )
                    
                    attachment = self.env['ir.attachment'].create({
                        'name': f"Shipping_Slip_{order.name}.pdf",
                        'type': 'binary',
                        'datas': base64.b64encode(pdf_content),
                        'res_model': 'sale.order',
                        'res_id': order.id,
                        'mimetype': 'application/pdf',
                    })
                    attachment_ids.append((4, attachment.id))
                except Exception as report_err:
                    _logger.error(f"CRITICAL: Failed to generate PDF shipping slip for {order.name}: {report_err}")

                email_list = [email.strip() for email in company_emails.split(',') if email.strip()]
                for email in email_list:
                    template.send_mail(
                        order.id, 
                        force_send=True, 
                        email_values={
                            'email_to': email, 
                            'recipient_ids': [],
                            'attachment_ids': attachment_ids
                        }
                    )
            except Exception as e:
                _logger.error(f"Error processing order confirmation notification for {order.name}: {str(e)}")
        return res