from odoo import models, fields, api, _
from datetime import date
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo.exceptions import UserError
from odoo.tools import float_round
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

    # This should be placed inside your sale.order.line model class
    @api.onchange('price_unit', 'discount', 'order_id.increase_price')
    def _onchange_check_min_price_priceunit_discount(self):
        """Onchange: block immediately when attempted effective price < reference effective price.
        Triggered when price_unit or discount edits happen, and when parent order's increase_price changes.
        """
        for line in self:
            order = line.order_id
            
            # Only run when the parent order explicitly requests the increase_price policy
            if not order or not getattr(order, 'increase_price', False):
                continue

            # Need a product to compute the reference price
            if not line.product_id:
                continue

            # Attempted values (onchange has edited values on the record)
            attempted_price = float(line.price_unit or 0.0)
            attempted_discount = float(line.discount or 0.0)
            attempted_effective = attempted_price * (1.0 - (attempted_discount / 100.0))

            # Reference list price & discount using the helper
            # Note: Ensure `_get_pricelist_reference_price` is available on sale.order.line
            listprice, listdiscount = line._get_pricelist_reference_price(product=line.product_id)
            reference_effective = listprice * (1.0 - (listdiscount or 0.0) / 100.0)

            # Round to product price precision to avoid float noise
            precision = self.env['decimal.precision'].precision_get('Product Price')
            attempted_effective = float_round(attempted_effective, precision_digits=precision)
            reference_effective = float_round(reference_effective, precision_digits=precision)

            if attempted_effective < reference_effective:
                prod_name = line.product_id.display_name
                raise UserError(_(
                    "You are not authorized to set a price below the allowed minimum.\n\n"
                    "Product: %s\n"
                    "Minimum allowed effective price: %.2f (List: %.2f, Discount: %.2f%%)\n"
                    "Your attempted effective price: %.2f (Unit: %.2f, Discount: %.2f%%)"
                ) % (
                    prod_name,
                    reference_effective, listprice, listdiscount,
                    attempted_effective, attempted_price, attempted_discount
                ))
            

    # This should be placed inside your sale.order.line model class
    def _get_pricelist_reference_price(self, product=None, qty=None, uom=None, date=None):
        """Compute reference (listprice, listdiscount) for given product/order line.
        If product is None, use self.product_id.
        This mirrors the onchange logic but returns values instead of writing fields.
        """
        self.ensure_one()
        order = self.order_id
        product = product or self.product_id
        
        if not product:
            return 0.0, 0.0

        # sale.order.line uses product_uom_qty instead of quantity
        qty = float(qty if qty is not None else (self.product_uom_qty or 1.0))
        uom = uom or getattr(self, "product_uom", False) or getattr(self, "product_uom_id", False) or False
        # sale.order uses date_order
        date = date or getattr(order, "date_order", None)

        # defaults from product
        listprice = product.lst_price or 0.0
        listdiscount = product.product_discount or 0.0

        pricelist = order.pricelist_id
        if not pricelist:
            return listprice, listdiscount

        price_pl = None
        rule_id = None
        try:
            if hasattr(pricelist, "_compute_price_rule"):
                price_data = pricelist._compute_price_rule(product, qty, uom, date)
                if isinstance(price_data, dict):
                    price_pl, rule_id = price_data.get(product.id, (None, None))
                elif isinstance(price_data, (list, tuple)):
                    price_pl = price_data[0] if len(price_data) > 0 else None
                    rule_id = price_data[1] if len(price_data) > 1 else None
            elif hasattr(pricelist, "_get_product_price"):
                price_pl = pricelist._get_product_price(product, qty, uom=uom, date=date)
                rule_id = None
        except Exception:
            # fallback to defaults
            return listprice, listdiscount

        if not rule_id:
            return product.lst_price or 0.0, (product.product_discount or 0.0)

        discount_policy = getattr(pricelist, "discount_policy", "unknown")
        if discount_policy == "with_discount":
            if price_pl is not None:
                listprice = float(price_pl)
            listdiscount = 0.0
        else:
            base_price = float(getattr(product.product_tmpl_id, "list_price", 0.0) or 0.0)
            if price_pl is not None and base_price:
                listdiscount = round((1.0 - (float(price_pl) / base_price)) * 100.0, 2)
                listprice = base_price
            else:
                listdiscount = 0.0
                listprice = base_price

        return float(listprice), float(listdiscount)

    # Non-stored computed field to dynamically pass group status to the UI
    is_price_locked = fields.Boolean(compute='_compute_is_price_locked', store=False)

    @api.depends_context('uid')  # Ensures context-safety per user session cache
    def _compute_is_price_locked(self):
        # Checks if the logged-in user belongs to the locking group
        has_lock_group = self.env.user.has_group('acc_enhance.group_lock_invoice_price')
        for line in self:
            line.is_price_locked = has_lock_group