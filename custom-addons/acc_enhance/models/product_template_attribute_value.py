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
        """Allows setting extra_price only when disable_extra_price is True."""
        for record in self:
            if record.disable_att_extra_price:
                record.price_extra = record.price_extra
            else:
                raise UserError("Extra price is only editable when 'Disable Extra Price' is set to True.")
            