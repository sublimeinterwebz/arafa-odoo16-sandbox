from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError
import json
from odoo.tools.misc import formatLang

class SalesOrder(models.Model):
    _inherit = 'sale.order.line'

    #@api.onchange('product_id')
    #def _onchange_product_id_set_price_before_discount(self):
    #    """Set the original price before discount when selecting a product."""
    #    for line in self:
    #        line.discount = line.product_id.product_discount

    def is_not_in_pricelist(self):
        """
        Return True if product is not included in the pricelist
        for the current line's quantity & uom.
        """
        for line in self:
            pricelist = line.order_id.pricelist_id
            product = line.product_id
            qty = line.product_uom_qty
            uom = line.product_uom

            if not pricelist or not product:
                return True  # No pricelist or product, treat as not included

            # Try to get rule
            rule_id = pricelist._get_product_rule(
                product=product,
                quantity=qty,
                uom=uom,
                date=line.order_id.date_order or fields.Date.today(),
                partner=line.order_id.partner_id,
            )

            if not rule_id:
                return True  # No rule matches for this quantity/UOM

        return False

    @api.onchange('product_id', 'product_uom_qty', 'order_id.pricelist_id', 'order_id.partner_id')
    def _onchange_check_pricelist_rule_and_discount_policy(self):
        for line in self:
            # No pricelist → reset to product defaults
            if not line.order_id.pricelist_id:
                if line.product_id:
                    line.price_unit = line.product_id.lst_price
                    line.discount = getattr(line.product_id, 'product_discount', 0.0)
                continue

            pricelist = line.order_id.pricelist_id
            qty = float(line.product_uom_qty or 1.0)
            uom = line.product_uom
            date = line.order_id.date_order or fields.Date.today()

            price_pl = None
            rule_id = None

            try:
                if hasattr(pricelist, '_compute_price_rule'):
                    price_data = pricelist._compute_price_rule(line.product_id, qty, uom, date)
                    if isinstance(price_data, dict):
                        price_pl, rule_id = price_data.get(line.product_id.id, (None, None))
                    elif isinstance(price_data, (list, tuple)):
                        price_pl = price_data[0] if len(price_data) > 0 else None
                        rule_id = price_data[1] if len(price_data) > 1 else None
                elif hasattr(pricelist, '_get_product_price'):
                    price_pl = pricelist._get_product_price(line.product_id, qty, uom=uom, date=date)
                    rule_id = None
            except Exception as e:
                return {
                    'warning': {
                        'title': 'Pricelist check error',
                        'message': f'Error while checking pricelist: {e}'
                    }
                }

            # If NO pricelist rule applies → revert to default price & discount
            if not rule_id:
                line.price_unit = line.product_id.lst_price
                line.discount = getattr(line.product_id, 'product_discount', 0.0)
                continue

            # If pricelist rule applies
            discount_policy = getattr(pricelist, 'discount_policy', 'unknown')
            if discount_policy == 'with_discount':
                if price_pl is not None:
                    line.price_unit = price_pl
                line.discount = 0.0
            else:
                base_price = float(getattr(line.product_id.product_tmpl_id, 'list_price', 0.0) or 0.0)
                if price_pl is not None and base_price:
                    computed_discount = round((1.0 - (float(price_pl) / base_price)) * 100.0, 2)
                    line.discount = computed_discount
                    line.price_unit = base_price
                else:
                    line.discount = 0.0
                    line.price_unit = base_price