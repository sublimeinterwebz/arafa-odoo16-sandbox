from odoo import fields, models, api
from odoo.exceptions import UserError

class ProductTemplateAttributeValue(models.Model):
    _inherit = "product.template.attribute.value"

    price_extra = fields.Float(string="Extra Price!", compute="_compute_price_extra", inverse="_inverse_price_extra", store=True)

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

    @api.depends("disable_att_extra_price", "product_discount", "generic_extra_price")
    def _compute_price_extra(self):
        for record in self:
            if record.disable_att_extra_price:
                record.price_extra = 0.0
            else:
                discount_factor = (100 - record.product_discount) / 100
                record.price_extra = record.generic_extra_price / discount_factor if discount_factor else 0.0

    def _inverse_price_extra(self):
        #Allows setting extra_price only when disable_att_extra_price is True, or value is 0.
        for record in self:
            if not record.disable_att_extra_price and record.price_extra != 0:
                raise UserError("Extra price is only editable when 'Disable Extra Price' is set to True.")

    @api.model_create_multi
    def create(self, vals_list):
        records = super(ProductTemplateAttributeValue, self).create(vals_list)
        # Force recompute after import/creation to ensure math is applied
        records._compute_price_extra() 
        return records

    def write(self, vals):
        # 1. Execute the standard update
        res = super(ProductTemplateAttributeValue, self).write(vals)
        
        # 2. Trigger the recompute for the records being updated
        # This ensures that even if an import updates an old record, the math is refreshed.
        for record in self:
            record._compute_price_extra()
            
        return res