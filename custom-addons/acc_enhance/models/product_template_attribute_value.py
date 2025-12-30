from odoo import fields, models, api
from odoo.exceptions import UserError
from odoo.tools import float_compare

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

    @api.model_create_multi
    def create(self, vals_list):
        # Set the bypass flag during creation
        records = super(ProductTemplateAttributeValue, self.with_context(extra_price_recompute=True)).create(vals_list)
        # Recompute once for the new records
        records._compute_price_extra()
        return records

    def write(self, vals):
        # 1. If the "Do Not Disturb" flag is set, just do the standard Odoo save and STOP.
        if self.env.context.get('extra_price_recompute'):
            return super(ProductTemplateAttributeValue, self).write(vals)

        # 2. Otherwise, do the standard save with the flag attached
        res = super(ProductTemplateAttributeValue, self.with_context(extra_price_recompute=True)).write(vals)
        
        # 3. Now that the record is saved, trigger the math (this won't loop because of the flag above)
        self._compute_price_extra()
        return res

    @api.depends("disable_att_extra_price", "product_discount", "generic_extra_price")
    def _compute_price_extra(self):
        for record in self:
            if record.disable_att_extra_price:
                new_val = 0.0
            else:
                discount_factor = (100 - record.product_discount) / 100
                new_val = record.generic_extra_price / discount_factor if discount_factor else 0.0
            
            # Optimization: Only trigger a write if the value actually changed
            if float_compare(record.price_extra, new_val, precision_digits=2) != 0:
                # This assignment triggers write(), but our flag in the context 
                # will prevent it from calling _compute_price_extra() again.
                record.with_context(extra_price_recompute=True).price_extra = new_val

    def _inverse_price_extra(self):
        for record in self:
            # Allow the system to set the value during recompute without throwing an error
            if self.env.context.get('extra_price_recompute'):
                continue
            if not record.disable_att_extra_price and record.price_extra != 0:
                raise UserError("Extra price is only editable when 'Disable Extra Price' is set to True.")

    """
    @api.depends("disable_att_extra_price", "product_discount", "generic_extra_price")
    def _compute_price_extra(self):
        for record in self:
            if record.disable_att_extra_price:
                record.price_extra = 0.0
            else:
                discount_factor = (100 - record.product_discount) / 100
                record.price_extra = record.generic_extra_price / discount_factor if discount_factor else 0.0
    """