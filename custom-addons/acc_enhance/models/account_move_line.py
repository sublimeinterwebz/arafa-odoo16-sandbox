from odoo import models, fields, api,exceptions, _   
from datetime import datetime
from odoo.exceptions import ValidationError
import logging
from odoo.exceptions import AccessError
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_round
from odoo.tools import float_compare, float_is_zero
from collections import defaultdict


_logger = logging.getLogger(__name__)


class Ledger_RS(models.Model):
    _inherit = 'account.move.line'
    _order = 'date asc'

    run_sum=fields.Float(string='Balance', compute="_compute_running_sum", store=False)

    run_sum_cash=fields.Float(string='Balance', compute="_compute_running_sum_cash", store=False)
    
    pre_balance = fields.Float(
        string='Initial Balance',
        compute='_compute_pre_balance',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    pre_balance_cash = fields.Float(
        string='Initial Balance',
        compute='_compute_pre_balance_cash',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    initial_balance = fields.Float(
        string='Initial Balance',
        compute='_compute_initial_balance',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )

    initial_balance_cash = fields.Float(
        string='Initial Balance',
        compute='_compute_initial_balance_cash',
        store=False,
        help="Sum of balances for records with dates smaller than the start_date in the context."
    )
    
    product_template_id = fields.Many2one(
        comodel_name='product.template',  
        string='Product ID',
        related='product_id.product_tmpl_id', 
        store=True,
        readonly=True
    )

    price_after_discount = fields.Float(
        string="Discounted Price",
        compute="_compute_price_after_discount",
        store=True
    )

    no_commission = fields.Boolean(
        string="No Commission",
        default=False,
    )

    def action_toggle_commission(self):
        for line in self:
            # This logic bypasses the UI 'readonly'
            line.no_commission = not line.no_commission

    @api.depends('price_unit', 'discount')
    def _compute_price_after_discount(self):
        for line in self:
            line.price_after_discount = line.price_unit * (1 - (line.discount) / 100)

    discount = fields.Float(
        string='Discount (%)',
        digits=(16, 8),  # 8 decimal places
        default=0.0,
    )

    list_price = fields.Float(
        string="Product List Price",
        related='product_id.lst_price',
        store=True,
        readonly=True
    )

    list_discount = fields.Float(
        string="Product Discount",
        related='product_id.product_tmpl_id.product_discount',
        store=True,
        readonly=True
    )

    list_price_ad = fields.Float(
        string="Net Price",
        related='product_id.price_after_discount',
        store=True,
        readonly=True
    )

    profit_percentage = fields.Char(
        string="Profit %", 
        compute='_compute_profit_percentage', 
        store=False, 
        readonly=True
    )

    price_unit_locked = fields.Float(
        string="Locked Unit Price",
        compute="_compute_price_unit_locked",
        store=True,
        readonly=True,
    )

    discount_locked = fields.Float(
        string="Locked Discount",
        compute="_compute_discount_locked",
        store=True,
        readonly=True,
    )

    is_lock_group_user = fields.Boolean(
        related="move_id.is_lock_group_user",
        store=False
    )

    @api.depends("discount")
    def _compute_discount_locked(self):
        for line in self:
            if line.discount:
                line.discount_locked = line.discount
            else:
                line.discount_locked = 0.0

    @api.depends("price_unit")
    def _compute_price_unit_locked(self):
        for line in self:
            if line.price_unit:
                line.price_unit_locked = line.price_unit
            else:
                line.price_unit_locked = 0.0

    @api.depends('list_price_ad', 'price_after_discount')
    def _compute_profit_percentage(self):
        """Compute the profit percentage and format it as a percentage string."""
        for record in self:
            if record.list_price_ad:  # Avoid division by zero
                profit = (record.list_price_ad - record.price_after_discount) / record.list_price_ad
                record.profit_percentage = f"{profit:.2%}"  # Format as percentage with two decimals
            else:
                record.profit_percentage = "N/A"  # If sale_price is 0 or missing, show 'N/A'
    

    @api.depends('date', 'balance', 'partner_id')
    def _compute_pre_balance(self):
        for record in self:
            # Get start_date from context or use today's date
            start_date = self.env.context.get('start_date')
            if not start_date:
                start_date = fields.Date.today()
            if isinstance(start_date, str):
                try:
                    start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
                except ValueError:
                    start_date = fields.Date.today()  # fallback

            domain = [
                ('date', '<', start_date),
                ('partner_id', '=', record.partner_id.id),
                ('parent_state', '=', 'posted'),
                ('account_id.account_type', '=', 'liability_payable'),
            ]

            domainb = [
                ('date', '<', start_date),
                ('partner_id', '=', record.partner_id.id),
                ('parent_state', '=', 'posted'),
                ('account_id.account_type', '=', 'asset_receivable'),
            ]

            lines = self.env['account.move.line'].search(domain)
            pre_balance1 = sum(lines.mapped('debit')) - sum(lines.mapped('credit'))

            linesb = self.env['account.move.line'].search(domainb)
            pre_balance2 = sum(linesb.mapped('debit')) - sum(linesb.mapped('credit'))

            record.pre_balance = pre_balance1 + pre_balance2
    
    @api.depends('date', 'balance', 'account_id')
    def _compute_pre_balance_cash(self):
        for record in self:
            # Get start_date from context or use today's date
            start_date = self.env.context.get('start_date')

            domain = [
                ('date', '<', start_date),
                ('account_id', '=', record.account_id.id),
                ('parent_state', '=', 'posted'),
            ]

            lines = self.env['account.move.line'].search(domain)
            record.pre_balance_cash = sum(lines.mapped('balance')) 


    @api.depends('balance')
    def _compute_running_sum(self):
        running_total = 0
        for record in self:
            running_total += record.balance
            record.run_sum = running_total + record.pre_balance
    
    @api.depends('balance')
    def _compute_running_sum_cash(self):
        running_total = 0
        for record in self:
            running_total += record.balance
            record.run_sum_cash = running_total + record.pre_balance_cash

    @api.depends('balance','run_sum')
    def _compute_initial_balance(self):
        for record in self:
            initial_running_total = record.run_sum - record.balance
            record.initial_balance = initial_running_total


    @api.depends('balance','run_sum_cash')
    def _compute_initial_balance_cash(self):
        for record in self:
            initial_running_total = record.run_sum_cash - record.balance
            record.initial_balance_cash = initial_running_total

    def is_not_in_pricelist(self):
        """
        Return True if product is not included in the pricelist
        for the current line's quantity & uom.
        """
        for line in self:
            pricelist = line.move_id.pricelist_id
            product = line.product_id
            qty = line.quantity
            uom = line.product_uom_id

            if not pricelist or not product:
                return True  # No pricelist or product, treat as not included

            # Try to get rule
            rule_id = pricelist._get_product_rule(
                product=product,
                quantity=qty,
                uom=uom,
                date=line.move_id.invoice_date or fields.Date.today(),
                partner=line.move_id.partner_id,
            )

            if not rule_id:
                return True  # No rule matches for this quantity/UOM

        return False
    
    @api.onchange('product_id', 'quantity', 'move_id.pricelist_id', 'move_id.partner_id')
    def _onchange_check_pricelist_rule_and_discount_policy(self):
        for line in self:
            # No pricelist → reset to product defaults
            if not line.move_id.pricelist_id:
                if line.move_id.move_type in ['out_invoice', 'out_refund'] and line.product_id:
                    line.price_unit = line.product_id.lst_price
                    line.discount = line.product_id.product_discount or 0.0
                continue

            pricelist = line.move_id.pricelist_id
            qty = float(line.quantity or 1.0)
            uom = getattr(line, 'product_uom', False) or getattr(line, 'product_uom_id', False) or False
            date = getattr(line.move_id, 'invoice_date', None) or getattr(line.move_id, 'date', None)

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

            # If NO pricelist rule applies, revert to default price & discount
            if not rule_id:
                line.price_unit = line.product_id.lst_price
                line.discount = line.product_id.product_discount or 0.0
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
    

    def _get_pricelist_reference_price_old(self, product=None, qty=None, uom=None, date=None):
        """Compute reference (listprice, listdiscount) for given product/move.
        If product is None, use self.product_id.
        This mirrors the onchange logic but returns values instead of writing fields.
        """
        self.ensure_one()
        move = self.move_id
        product = product or self.product_id
        if not product:
            return 0.0, 0.0

        qty = float(qty if qty is not None else (self.quantity or 1.0))
        uom = uom or getattr(self, "product_uom", False) or getattr(self, "product_uom_id", False) or False
        date = date or getattr(move, "invoice_date", None) or getattr(move, "date", None)

        # defaults from product
        listprice = product.lst_price or 0.0
        listdiscount = product.product_discount or 0.0

        pricelist = move.pricelist_id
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
    
    
    is_increase_price_policy = fields.Boolean(related='move_id.increase_price')
    parent_move_type = fields.Selection(related='move_id.move_type')

    def _get_pricelist_reference_price(self, product=None, qty=None, uom=None, date=None):
        """Compute reference (listprice, listdiscount) for given product/move."""
        self.ensure_one()
        line = self._origin if hasattr(self, '_origin') and self._origin else self
        move = line.move_id or self.move_id or self.env.context.get('default_move_id')

        product = product or line.product_id or self.product_id
        if not product:
            return 0.0, 0.0

        qty = float(qty if qty is not None else (line.quantity or self.quantity or 1.0))
        uom = uom or getattr(line, "product_uom", False) or getattr(self, "product_uom", False) or getattr(self, "product_uom_id", False) or False
        date = date or getattr(move, "invoice_date", None) or getattr(move, "date", None)

        listprice = product.lst_price or 0.0
        listdiscount = product.product_discount or 0.0

        pricelist = move.pricelist_id if move else False
        if not pricelist and move and move.partner_id:
            pricelist = move.partner_id.property_product_pricelist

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

    # 2. FRONTEND UX: Immediate Warning 
    @api.onchange('price_unit', 'discount', 'is_increase_price_policy')
    def _onchange_check_min_price_priceunit_discount(self):
        for line in self:
            # Use the reliable bridge fields!
            if not line.is_increase_price_policy:
                continue
            if line.parent_move_type not in ['out_invoice', 'out_refund']:
                continue
            if not line.product_id:
                continue

            attempted_price = float(line.price_unit or 0.0)
            attempted_discount = float(line.discount or 0.0)
            attempted_effective = attempted_price * (1.0 - (attempted_discount / 100.0))

            listprice, listdiscount = line._get_pricelist_reference_price(product=line.product_id)
            reference_effective = listprice * (1.0 - (listdiscount or 0.0) / 100.0)

            precision = self.env['decimal.precision'].precision_get('Product Price')
            attempted_effective = float_round(attempted_effective, precision_digits=precision)
            reference_effective = float_round(reference_effective, precision_digits=precision)

            if attempted_effective < reference_effective:
                prod_name = line.product_id.display_name
                raise UserError(_(
                    "You are not authorized to set price below the allowed minimum.\n\n"
                    "Product: %s\n"
                    "Minimum allowed effective price: %.2f (List: %.2f, Discount: %.2f%%)\n"
                    "Your attempted effective price: %.2f (Unit: %.2f, Discount: %.2f%%)"
                ) % (
                    prod_name,
                    reference_effective, listprice, listdiscount,
                    attempted_effective, attempted_price, attempted_discount
                ))

    # 3. BACKEND ENFORCEMENT: Database Block
    @api.constrains('price_unit', 'discount', 'product_id', 'quantity')
    def _check_min_price_priceunit_discount(self):
        for line in self:
            # Use the reliable bridge fields!
            if not line.is_increase_price_policy:
                continue
            if line.parent_move_type not in ['out_invoice', 'out_refund']:
                continue
            if not line.product_id:
                continue

            attempted_price = float(line.price_unit or 0.0)
            attempted_discount = float(line.discount or 0.0)
            attempted_effective = attempted_price * (1.0 - (attempted_discount / 100.0))

            listprice, listdiscount = line._get_pricelist_reference_price(product=line.product_id)
            reference_effective = listprice * (1.0 - (listdiscount or 0.0) / 100.0)

            precision = self.env['decimal.precision'].precision_get('Product Price')
            attempted_effective = float_round(attempted_effective, precision_digits=precision)
            reference_effective = float_round(reference_effective, precision_digits=precision)

            if attempted_effective < reference_effective:
                prod_name = line.product_id.display_name
                raise ValidationError(_(
                    "You are not authorized to set price below the allowed minimum.\n\n"
                    "Product: %s\n"
                    "Minimum allowed effective price: %.2f (List: %.2f, Discount: %.2f%%)\n"
                    "Your attempted effective price: %.2f (Unit: %.2f, Discount: %.2f%%)"
                ) % (
                    prod_name,
                    reference_effective, listprice, listdiscount,
                    attempted_effective, attempted_price, attempted_discount
                ))
    

from odoo import models, fields
from odoo.tools.float_utils import float_compare, float_is_zero
from collections import defaultdict

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _apply_price_difference(self):
        svl_vals_list = []
        aml_vals_list = []
        for line in self:
            line = line.with_company(line.company_id)
            po_line = line.purchase_line_id
            if not po_line:
                continue

            uom = line.product_uom_id or line.product_id.uom_id
            
            # Use 'tq' if available, else standard quantity
            qf = getattr(line.product_id, 'qf_value', 1.0) or 1.0
            is_adj = qf != 1.0 and hasattr(line, 'tq') and line.tq
            
            curr_qty = line.tq if is_adj else line.quantity
            # Adjust PO history to match the 'Units' language
            po_received = po_line.qty_received * qf if is_adj else po_line.qty_received
            po_invoiced = po_line.qty_invoiced * qf if is_adj else po_line.qty_invoiced

            # Corrected Guardrail
            quantity = po_received - (po_invoiced - curr_qty)
            quantity = max(min(curr_qty, quantity), 0)
            
            if float_is_zero(quantity, precision_rounding=uom.rounding):
                continue

            layers = line._get_valued_in_moves().stock_valuation_layer_ids.filtered(
                lambda svl: svl.product_id == line.product_id and not svl.stock_valuation_layer_id
            )
            if not layers:
                continue

            # Pass to the carefully rewritten generator
            new_svl_vals_list, new_aml_vals_list = line._custom_generate_price_difference_vals(layers, is_adj)
            svl_vals_list += new_svl_vals_list
            aml_vals_list += new_aml_vals_list
            
        return self.env['stock.valuation.layer'].sudo().create(svl_vals_list), \
               self.env['account.move.line'].sudo().create(aml_vals_list)

    def _custom_generate_price_difference_vals(self, layers, is_adj):
        """
        Rewritten core logic to replace line.quantity with line.tq 
        specifically for price difference calculations.
        """
        self.ensure_one()
        po_line = self.purchase_line_id
        product_uom = self.product_id.uom_id
        qf = getattr(self.product_id, 'qf_value', 1.0) or 1.0

        # Build history
        history = [(layer.create_date, False, layer) for layer in layers]
        am_state_field = self.env['ir.model.fields'].search([('model', '=', 'account.move'), ('name', '=', 'state')], limit=1)
        
        for aml in po_line.invoice_lines:
            if aml.move_id.state != 'posted':
                continue
            move = aml.move_id
            state_trackings = move.message_ids.tracking_value_ids.filtered(lambda t: t.field == am_state_field).sorted('id')
            time = state_trackings[-1:].create_date or move.create_date
            history.append((time, aml, False))
            
        history.sort(key=lambda item: (item[0], bool(item[1]), (item[1] or item[2]).id))

        layers_and_invoices_qties = defaultdict(lambda: [0, 0])
        qty_to_invoice_per_layer = defaultdict(lambda: [0, 0])

        history.append((False, self, False))
        for _time, aml, layer in history:
            if layer:
                total_layer_qty_to_invoice = abs(layer.quantity)
                qty_to_invoice_per_layer[layer] = [total_layer_qty_to_invoice, total_layer_qty_to_invoice]
            else:
                invoice = aml.move_id
                # CRITICAL: Use tq for current line, scale standard quantity for old lines
                aml_qty = aml.tq if (aml == self and is_adj) else (aml.quantity * qf if is_adj else aml.quantity)
                
                layers_to_consume = [(l, qty_to_invoice_per_layer[l][1]) for l in qty_to_invoice_per_layer if l.stock_move_id._is_in()]
                
                while float_compare(aml_qty, 0, precision_rounding=product_uom.rounding) > 0 and layers_to_consume:
                    layer, total_layer_qty_to_invoice = layers_to_consume.pop(0)
                    if float_is_zero(total_layer_qty_to_invoice, precision_rounding=product_uom.rounding):
                        continue
                    common_qty = min(aml_qty, total_layer_qty_to_invoice)
                    aml_qty -= common_qty
                    qty_to_invoice_per_layer[layer][1] -= common_qty
                    layers_and_invoices_qties[(layer, invoice)] = [common_qty, common_qty]

        # Final Valuation Phase
        invoice = self.move_id
        svl_vals_list = []
        aml_vals_list = []
        
        for layer in layers:
            invoicing_layer_qty = layers_and_invoices_qties[(layer, invoice)][1]
            if float_is_zero(invoicing_layer_qty, precision_rounding=product_uom.rounding):
                continue
                
            total_layer_qty_to_invoice = qty_to_invoice_per_layer[layer][0]
            out_layer_qty = total_layer_qty_to_invoice - layer.remaining_qty
            
            # Determine how much is already out vs on hand
            invoiced_layer_qty = total_layer_qty_to_invoice - qty_to_invoice_per_layer[layer][1] - invoicing_layer_qty
            remaining_out_qty_to_invoice = max(0, out_layer_qty - invoiced_layer_qty)
            out_qty_to_invoice = min(remaining_out_qty_to_invoice, invoicing_layer_qty)
            qty_to_correct = invoicing_layer_qty - out_qty_to_invoice
            
            layer_price_unit = layer.value / layer.quantity if layer.quantity else 0
            
            # Unit Price from Bill (converted to company currency)
            aml_gross_price_unit = self._get_gross_unit_price()
            # If we are comparing to unit cost in SVL, we must use the price per Unit
            # Price of 1 Item ($1619) must be converted to Price of 1 m2 ($460)
            aml_price_unit = (aml_gross_price_unit / self.currency_rate) / qf if is_adj else (aml_gross_price_unit / self.currency_rate)
            aml_price_unit = self.product_uom_id._compute_price(aml_price_unit, product_uom)

            unit_valuation_difference = aml_price_unit - layer_price_unit

            # 1. Handle Out Quantities (Journal Items)
            if not float_is_zero(unit_valuation_difference, precision_rounding=self.company_id.currency_id.rounding):
                if out_qty_to_invoice > 0:
                    # Convert difference back to Bill currency for the AML
                    diff_curr = unit_valuation_difference * self.currency_rate
                    aml_vals_list += self._prepare_pdiff_aml_vals(out_qty_to_invoice, diff_curr)

                # 2. Handle On Hand (SVL adjustment)
                if qty_to_correct > 0:
                    po_pu_curr = po_line.currency_id._convert(po_line.price_unit, self.currency_id, self.company_id, self.date, round=False)
                    # We compare the scaled PO price to the scaled Bill price
                    price_diff_curr = (po_pu_curr / qf if is_adj else po_pu_curr) - (aml_gross_price_unit / qf if is_adj else aml_gross_price_unit)
                    
                    svl_vals = self._prepare_pdiff_svl_vals(layer, qty_to_correct, unit_valuation_difference, price_diff_curr)
                    layer.remaining_value += svl_vals['value']
                    svl_vals_list.append(svl_vals)
                    
        return svl_vals_list, aml_vals_list
    
    def action_open_payment_form(self):
        self.ensure_one()
        # Find the payment linked to the move this line belongs to
        payment = self.payment_id or self.move_id.payment_id
        
        if payment:
            # Get the ID of your specific custom view
            view_id = self.env.ref('acc_enhance.view_account_payment_form_2').id
            
            return {
                'name': 'Account Payment',
                'type': 'ir.actions.act_window',
                'res_model': 'account.payment',
                'res_id': payment.id,
                'view_mode': 'form',
                'views': [[view_id, 'form']],
                'target': 'current',
            }
        else:
            # Fallback: If no payment exists, just open the Journal Entry (Move)
            return {
                'name': 'Journal Entry',
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': self.move_id.id,
                'view_mode': 'form',
                'target': 'current',
            }