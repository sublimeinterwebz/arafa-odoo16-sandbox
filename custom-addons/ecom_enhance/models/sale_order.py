from odoo import models, fields, api

class SaleOrder(models.Model):
    _inherit = 'sale.order'

"""
    def _cart_update(self, product_id=None, line_id=None, add_qty=0, set_qty=0, **kwargs):
        res = super(SaleOrder, self)._cart_update(
            product_id=product_id, line_id=line_id, add_qty=add_qty, set_qty=set_qty, **kwargs
        )
        self._apply_custom_discount_policy()
        return res

    def update_prices(self):
        #Intercepts Odoo's website checkout price refresh to preserve custom discounts.
        res = super(SaleOrder, self).update_prices()
        self._apply_custom_discount_policy()
        return res

    def write(self, vals):
        res = super(SaleOrder, self).write(vals)
        if any(key in vals for key in ['order_line', 'pricelist_id', 'partner_id', 'partner_shipping_id']):
            if not self.env.context.get('skip_custom_pricing'):
                self.with_context(skip_custom_pricing=True)._apply_custom_discount_policy()
        return res


    def _apply_custom_discount_policy(self):
        for order in self:
            for line in order.order_line:
                if not line.exists() or not line.product_id:
                    continue
                
                pricelist = order.pricelist_id
                qty = float(line.product_uom_qty or 1.0)
                uom = line.product_uom or line.product_id.uom_id
                date = order.date_order or fields.Date.today()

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
                except Exception:
                    pass

                if not rule_id:
                    line.write({
                        'price_unit': line.product_id.lst_price,
                        'discount': getattr(line.product_id, 'product_discount', 0.0)
                    })
                else:
                    discount_policy = getattr(pricelist, 'discount_policy', 'unknown')
                    if discount_policy == 'with_discount':
                        line.write({
                            'price_unit': price_pl if price_pl is not None else line.price_unit,
                            'discount': 0.0
                        })
                    else:
                        base_price = float(getattr(line.product_id.product_tmpl_id, 'list_price', 0.0) or 0.0)
                        if price_pl is not None and base_price:
                            computed_discount = round((1.0 - (float(price_pl) / base_price)) * 100.0, 2)
                            line.write({
                                'discount': computed_discount,
                                'price_unit': base_price
                            })
                        else:
                            line.write({
                                'discount': 0.0,
                                'price_unit': base_price
                            })

            order._compute_amounts()
"""