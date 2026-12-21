from odoo import fields, models, api, _


class ProductTemplateAttributeValue(models.Model):
    _inherit = "product.template.attribute.value"

    ecommerce_discount = fields.Float(
        related="product_tmpl_id.ecommerce_discount",
        store=False,
        readonly=True,
    )

    ecom_base_price_extra = fields.Float(
        string="eCommerce Extra Price (Base)",
        digits='Product Price',
        default=0.0,
        help=(
            "Desired net extra price increase on the website AFTER the product's "
            "eCommerce Discount (%) is applied. Editable when 'Disable Attribute Extra Price' is checked."
        ),
    )

    ecom_price_extra = fields.Float(
        string="eCommerce Extra Price (Adjusted)",
        digits='Product Price',
        compute="_compute_ecom_price_extra",
        store=True,
        readonly=True,
        help=(
            "Pre-discount eCommerce extra price automatically calculated so that applying "
            "the eCommerce Discount (%) yields the exact Base net increase."
        ),
    )

    ecom_user_message = fields.Html(
        compute="_compute_ecom_user_message",
    )

    @api.depends(
        'product_tmpl_id.disable_att_extra_price',
        'product_tmpl_id.ecommerce_discount',
        'product_attribute_value_id.generic_extra_price',
        'ecom_base_price_extra',
    )
    def _compute_ecom_price_extra(self):
        for record in self:
            ecom_disc = record.product_tmpl_id.ecommerce_discount or 0.0
            discount_factor = (100.0 - ecom_disc) / 100.0
            if record.product_tmpl_id.disable_att_extra_price:
                base_val = record.ecom_base_price_extra or 0.0
            else:
                base_val = record.product_attribute_value_id.generic_extra_price or 0.0

            if discount_factor > 0.0:
                record.ecom_price_extra = base_val / discount_factor
            else:
                record.ecom_price_extra = base_val

    @api.depends(
        'product_tmpl_id.disable_att_extra_price',
        'product_tmpl_id.ecommerce_discount',
        'ecom_base_price_extra',
        'ecom_price_extra',
        'product_attribute_value_id.generic_extra_price',
    )
    def _compute_ecom_user_message(self):
        for record in self:
            ecom_disc = record.product_tmpl_id.ecommerce_discount or 0.0
            if not record.product_tmpl_id.disable_att_extra_price:
                record.ecom_user_message = _(
                    "eCommerce Extra Price is <b>auto-calculated</b> from Generic Extra Price "
                    "(adjusted to <b>%s</b> for %.2f%% eCommerce discount). "
                    "To enter a custom eCommerce extra price, check <b>Disable Attribute Extra Price</b>."
                ) % (f"{record.ecom_price_extra:.2f}", ecom_disc)
            elif ecom_disc > 0.0 and record.ecom_base_price_extra:
                record.ecom_user_message = _(
                    "Pre-discount eCommerce extra price is automatically set to <b>%s</b> "
                    "so that after the %.2f%% eCommerce discount, the net increase is <b>%s</b>."
                ) % (
                    f"{record.ecom_price_extra:.2f}",
                    ecom_disc,
                    f"{record.ecom_base_price_extra:.2f}",
                )
            else:
                record.ecom_user_message = False
