from odoo import fields, models, api, _
from odoo.exceptions import UserError
from odoo.tools import float_compare

class ProductTemplateAttributeValue(models.Model):
    _inherit = "product.template.attribute.value"

    generic_extra_price = fields.Float(
        related="product_attribute_value_id.generic_extra_price",
        store=False,
        readonly=True
    )

    product_discount = fields.Float(
        related="product_tmpl_id.product_discount",
        store=False,
        readonly=True
    )

    disable_att_extra_price = fields.Boolean(
        related="product_tmpl_id.disable_att_extra_price",
        store=False,
        readonly=True
    )

    price_extra = fields.Float(string="Extra Price!", compute="_compute_price_extra", inverse="_inverse_price_extra", store=True)

    user_message = fields.Html(compute="_compute_user_message")

    @api.depends('disable_att_extra_price', 'price_extra', 'product_discount')
    def _compute_user_message(self):
        for record in self:
            if not record.disable_att_extra_price:
                # MESSAGE 1: Locked Mode
                record.user_message = _(
                    "The Price Extra field is <b>not editable</b>. "
                    "To make it editable, you need to check <b>Disable Generic Extra Price</b>."
                )
            else:
                # MESSAGE 2: Manual Mode (Adjusted)
                if record.product_discount > 0:
                    discount_factor = (100 - record.product_discount) / 100
                    # Reconstruct the "input" the user typed
                    original_input = record.price_extra * discount_factor
                    record.user_message = _(
                        "The entered value is <b>readjusted</b> to account for the product discount. "
                        "Base value: %s"
                    ) % (f"{original_input:.2f}")
                else:
                    record.user_message = False
    
    @api.depends("disable_att_extra_price", "product_discount", "generic_extra_price")
    def _compute_price_extra(self):
        for record in self:
            if record.disable_att_extra_price:
                record.price_extra = 0.0
            else:
                discount_factor = (100 - record.product_discount) / 100
                record.price_extra = record.generic_extra_price / discount_factor if discount_factor else 0.0

    def _inverse_price_extra(self):
        for record in self:
            discount_factor = (100 - record.product_discount) / 100    
                # If there's a discount (factor != 1), adjust the user's input
            if discount_factor and discount_factor != 1.0 and record.disable_att_extra_price:
                # Logic: If user types 100 and discount is 20%, 
                # we store 100 / 0.8 = 125
                adjusted_value = record.price_extra / discount_factor
                record.price_extra = adjusted_value

    @api.model_create_multi
    def create(self, vals_list):
        # 1. Create the records normally
        records = super(ProductTemplateAttributeValue, self).create(vals_list)
        
        # 2. Force the calculation for new records where disable is False
        for record in records:
            if not record.disable_att_extra_price:
                discount_factor = (100 - record.product_discount) / 100
                target_price = record.generic_extra_price / discount_factor if discount_factor else 0.0
                
                # Use super().write to set the value without triggering the 'write' loop
                super(ProductTemplateAttributeValue, record).write({'price_extra': target_price})
        
        return records

    def write(self, vals):
        # 1. Standard update
        res = super(ProductTemplateAttributeValue, self).write(vals)
        
        # 2. Only re-sync if the underlying factors changed
        # This prevents the recursion error (infinite loop)
        trigger_fields = ['generic_extra_price', 'product_discount', 'disable_att_extra_price']
        if any(f in vals for f in trigger_fields):
            for record in self:
                # If specifically toggled to True, ensure it's 0.0
                if vals.get('disable_att_extra_price') == True:
                    target_price = 0.0
                # If it's False (or staying False), follow the formula
                elif not record.disable_att_extra_price:
                    discount_factor = (100 - record.product_discount) / 100
                    target_price = record.generic_extra_price / discount_factor if discount_factor else 0.0
                else:
                    continue # Manual mode, don't overwrite
                
                if float_compare(record.price_extra, target_price, precision_digits=2) != 0:
                    super(ProductTemplateAttributeValue, record).write({'price_extra': target_price})
            
        return res