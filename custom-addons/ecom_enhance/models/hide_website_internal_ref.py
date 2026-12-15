# -*- coding: utf-8 -*-
from odoo import models
from odoo.http import request


def _is_website_frontend():
    """Return True only when serving a website/eCommerce frontend HTTP request."""
    try:
        return bool(request and getattr(request, 'is_frontend', False))
    except RuntimeError:
        return False


class ProductProductHideWebsiteRef(models.Model):
    _inherit = 'product.product'

    def name_get(self):
        if _is_website_frontend():
            return super(
                ProductProductHideWebsiteRef,
                self.with_context(display_default_code=False),
            ).name_get()
        return super().name_get()

    def get_product_multiline_description_sale(self):
        if _is_website_frontend():
            return super(
                ProductProductHideWebsiteRef,
                self.with_context(display_default_code=False),
            ).get_product_multiline_description_sale()
        return super().get_product_multiline_description_sale()


class ProductTemplateHideWebsiteRef(models.Model):
    _inherit = 'product.template'

    def name_get(self):
        if _is_website_frontend():
            # Core Odoo 16 product.template.name_get() always prepends [default_code]
            # without checking display_default_code, so return plain template name on frontend.
            return [(template.id, template.name or '') for template in self]
        return super().name_get()

    def _get_combination_info(
        self,
        combination=False,
        product_id=False,
        add_qty=1,
        pricelist=False,
        parent_combination=False,
        only_template=False,
    ):
        if _is_website_frontend():
            return super(
                ProductTemplateHideWebsiteRef,
                self.with_context(display_default_code=False),
            )._get_combination_info(
                combination=combination,
                product_id=product_id,
                add_qty=add_qty,
                pricelist=pricelist,
                parent_combination=parent_combination,
                only_template=only_template,
            )
        return super()._get_combination_info(
            combination=combination,
            product_id=product_id,
            add_qty=add_qty,
            pricelist=pricelist,
            parent_combination=parent_combination,
            only_template=only_template,
        )


class SaleOrderLineHideWebsiteRef(models.Model):
    _inherit = 'sale.order.line'

    def get_sale_order_line_multiline_description_sale(self, product):
        if _is_website_frontend() or (self.order_id and getattr(self.order_id, 'website_id', False)):
            product = product.with_context(display_default_code=False)
            return super(
                SaleOrderLineHideWebsiteRef,
                self.with_context(display_default_code=False),
            ).get_sale_order_line_multiline_description_sale(product)
        return super().get_sale_order_line_multiline_description_sale(product)
