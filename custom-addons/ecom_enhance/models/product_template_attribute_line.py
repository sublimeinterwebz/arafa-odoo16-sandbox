from odoo import models, fields


class ProductTemplateAttributeLine(models.Model):
    _inherit = 'product.template.attribute.line'

    show_separately_on_ecom = fields.Boolean(
        string="Show Separately on eCommerce",
        default=False,
        help="If checked, each value of this attribute will appear as a separate standalone product card in the eCommerce shop."
    )


class ProductTemplateAttributeValue(models.Model):
    _inherit = 'product.template.attribute.value'

    def _is_hidden_on_website(self, separate_ptavs=None):
        """
        Return True when this attribute value should be hidden on the website product page:
        1. If its attribute line is marked show_separately_on_ecom and a specific value is active
           in context, hide all other values of that line so only the active value remains
           (causing Odoo's sale.variants to render the line as d-none while keeping the selection).
        2. For other attribute lines on the same product template, hide values that have no active,
           non-hidden variant matching the active show_separately_on_ecom value(s).
        3. Otherwise, hide values whose active variants are all marked website_hidden.
        """
        self.ensure_one()
        if self.attribute_id.create_variant == 'no_variant':
            return False

        if separate_ptavs:
            tmpl_sep = separate_ptavs.filtered(
                lambda p: p.product_tmpl_id.id == self.product_tmpl_id.id
            )
            if tmpl_sep:
                if getattr(self.attribute_line_id, 'show_separately_on_ecom', False):
                    return self.id not in tmpl_sep.ids

                sep_ids = set(tmpl_sep.ids)
                variants = self.sudo().ptav_product_variant_ids.filtered('active')
                if not variants:
                    return False
                matching_visible = variants.filtered(
                    lambda v: not v.website_hidden
                    and sep_ids.issubset(set(v.product_template_attribute_value_ids.ids))
                )
                return not bool(matching_visible)

        variants = self.sudo().ptav_product_variant_ids.filtered('active')
        return bool(variants) and all(v.website_hidden for v in variants)

    def _only_active(self):
        """Exclude attribute values hidden on eCommerce and filter by active show_separately_on_ecom value."""
        res = super()._only_active()
        if self.env.context.get('website_id'):
            separate_ids = self.env.context.get('separate_ecom_ptav_ids')
            separate_ptavs = (
                self.sudo().browse(separate_ids).exists()
                if separate_ids
                else self.env['product.template.attribute.value']
            )
            res = res.filtered(
                lambda ptav: not ptav._is_hidden_on_website(separate_ptavs=separate_ptavs)
            )
        return res