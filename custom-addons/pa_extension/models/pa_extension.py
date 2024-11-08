from odoo import models, fields, api
from odoo.tools import frozendict

class PA_extension(models.Model):
    _inherit = 'product.attribute'

    quantifiable = fields.Boolean(string="Quantifiable", default=False)



class PAV_extension(models.Model):
    _inherit = 'product.attribute.value'
    name_b = fields.Char(string="Name", required=True)
    width = fields.Float(string="Width", default=1)
    length = fields.Float(string="Length", default=1)
    roll = fields.Boolean(string="Carpet Roll", default=False)
    qf = fields.Float(string="Quantity Factor", compute='_compute_area', store=True)
    size_name = fields.Text(string='Carpet Size', compute='_compute_size_name')
    @api.depends('width', 'length')
    def _compute_area(self):
        for record in self:
            record.qf = record.width * record.length

    @api.onchange('roll')
    def _onchange_roll(self):
        for record in self:
            if record.roll:
                record.length = 1  # Set length to 1 if roll is True
            else:
                record.length = 1  # Or leave it to whatever logic you need        

    @api.depends('width', 'length', 'roll')
    def _compute_size_name(self):
        for record in self:
            if record.roll:
                # If roll is True, prefix the second float with 'roll'
                record.size_name = f"Roll W {str(record.width)}"
            else:
                # If roll is False, concatenate with 'x' in between
                #record.concatenated_value = f"{str(record.float1)} x {str(record.float2)}"
                record.size_name = "{} x {}".format(str(record.width), str(record.length))

    name = fields.Char(compute="_compute_name", store=True, readonly=True, required=True)

    @api.model
    def create(self, vals):
        #"""Ensure 'name' is populated before creation."""
        attribute_id = vals.get('attribute_id')
        attribute = self.env['product.attribute'].browse(attribute_id)

        if attribute and attribute.quantifiable:
            vals['name'] = vals.get('size_name', 'Unnamed Size')
        else:
            vals['name'] = vals.get('name_b', 'Unnamed Value')

        return super(PAV_extension, self).create(vals)

    @api.depends('size_name', 'name_b', 'attribute_id.quantifiable')
    def _compute_name(self):
        #"""Compute 'name' after creation."""
        for rec in self:
            if rec.attribute_id and rec.attribute_id.quantifiable:
                rec.name = rec.size_name or "Unnamed Size"
            else:
                rec.name = rec.name_b or "Unnamed Value"

class ProductQF(models.Model):
    _inherit = 'product.product'
    qf_value = fields.Float(string='Quantity Factor', compute='_compute_qf_value', store=True, default = 1)
    unit_price = fields.Float(string='Unit Price', compute = '_compute_unit_price', store=True)

    @api.depends('product_template_attribute_value_ids.product_attribute_value_id.qf' )
    def _compute_qf_value(self):
        for product in self:
            #qf_values = product.mapped('product_template_attribute_value_ids.product_attribute_value_id.qf')
            #product.qf_value = qf_values[0] if qf_values else 1.0

            # Check if the product has any variants
            if not product.product_tmpl_id.product_variant_ids:
                product.qf_value = 1.0  # Default to 1.0 if no variants exist
                continue  # Skip to the next product

            # Get the qf values from attribute values
            qf_values = product.mapped('product_template_attribute_value_ids.product_attribute_value_id.qf')

            # Set qf_value based on the retrieved qf values or default to 1.0
            product.qf_value = qf_values[0] if qf_values else 1.0

    @api.depends('qf_value', 'lst_price' )
    def _compute_unit_price(self):        
         for product in self:
            product.unit_price = product.qf_value * product.lst_price

class SalesInvoice_QF(models.Model):
    _inherit = 'account.move.line'
    qf_value = fields.Float (string = "Quantity Factor", related="product_id.qf_value", store=True)
    tq = fields.Float(compute='_compute_tq', store=True, string="TQ")

    @api.depends('quantity', 'qf_value')
    def _compute_tq(self):
        for line in self:
            line.tq = line.quantity * line.qf_value
    
    @api.depends('quantity', 'discount', 'price_unit', 'tax_ids', 'currency_id','qf_value')
    def _compute_totals(self):
        for line in self:
            if line.display_type != 'product':
                line.price_total = line.price_subtotal = False
            # Compute 'price_subtotal'.
            line_discount_price_unit = line.price_unit * (1 - (line.discount / 100.0)) * line.qf_value
            subtotal = line.quantity * line_discount_price_unit

            # Compute 'price_total'.
            if line.tax_ids:
                taxes_res = line.tax_ids.compute_all(
                    line_discount_price_unit,
                    quantity=line.quantity,
                    currency=line.currency_id,
                    product=line.product_id,
                    partner=line.partner_id,
                    is_refund=line.is_refund,
                )
                line.price_subtotal = taxes_res['total_excluded']
                line.price_total = taxes_res['total_included']
            else:
                line.price_total = line.price_subtotal = subtotal
    
    @api.depends('tax_ids', 'currency_id', 'partner_id', 'analytic_distribution', 'balance', 'partner_id', 'move_id.partner_id', 'price_unit', 'quantity','qf_value')
    def _compute_all_tax(self):
        for line in self:
            sign = line.move_id.direction_sign
            if line.display_type == 'tax':
                line.compute_all_tax = {}
                line.compute_all_tax_dirty = False
                continue
            if line.display_type == 'product' and line.move_id.is_invoice(True):
                amount_currency = sign * line.price_unit * (1 - line.discount / 100) * line.qf_value
                handle_price_include = True
                quantity = line.quantity
            else:
                amount_currency = line.amount_currency
                handle_price_include = False
                quantity = 1
            compute_all_currency = line.tax_ids.compute_all(
                amount_currency,
                currency=line.currency_id,
                quantity=quantity,
                product=line.product_id,
                partner=line.move_id.partner_id or line.partner_id,
                is_refund=line.is_refund,
                handle_price_include=handle_price_include,
                include_caba_tags=line.move_id.always_tax_exigible,
                fixed_multiplicator=sign,
            )
            rate = line.amount_currency / line.balance if line.balance else 1
            line.compute_all_tax_dirty = True
            line.compute_all_tax = {
                frozendict({
                    'tax_repartition_line_id': tax['tax_repartition_line_id'],
                    'group_tax_id': tax['group'] and tax['group'].id or False,
                    'account_id': tax['account_id'] or line.account_id.id,
                    'currency_id': line.currency_id.id,
                    'analytic_distribution': ((tax['analytic'] or not tax['use_in_tax_closing']) and line.move_id.state == 'draft') and line.analytic_distribution,
                    'tax_ids': [(6, 0, tax['tax_ids'])],
                    'tax_tag_ids': [(6, 0, tax['tag_ids'])],
                    'partner_id': line.move_id.partner_id.id or line.partner_id.id,
                    'move_id': line.move_id.id,
                    'display_type': line.display_type,
                }): {
                    'name': tax['name'] + (' ' + _('(Discount)') if line.display_type == 'epd' else ''),
                    'balance': tax['amount'] / rate,
                    'amount_currency': tax['amount'],
                    'tax_base_amount': tax['base'] / rate * (-1 if line.tax_tag_invert else 1),
                }
                for tax in compute_all_currency['taxes']
                if tax['amount']
            }
            if not line.tax_repartition_line_id:
                line.compute_all_tax[frozendict({'id': line.id})] = {
                    'tax_tag_ids': [(6, 0, compute_all_currency['base_tags'])],
                }

  
###############################################################################################################################3
class AccountMove_QF(models.Model):
    _inherit = "account.move"
    @api.depends(
        'line_ids.matched_debit_ids.debit_move_id.move_id.payment_id.is_matched',
        'line_ids.matched_debit_ids.debit_move_id.move_id.line_ids.amount_residual',
        'line_ids.matched_debit_ids.debit_move_id.move_id.line_ids.amount_residual_currency',
        'line_ids.matched_credit_ids.credit_move_id.move_id.payment_id.is_matched',
        'line_ids.matched_credit_ids.credit_move_id.move_id.line_ids.amount_residual',
        'line_ids.matched_credit_ids.credit_move_id.move_id.line_ids.amount_residual_currency',
        'line_ids.balance',
        'line_ids.price_subtotal',
        'line_ids.currency_id',
        'line_ids.amount_currency',
        'line_ids.amount_residual',
        'line_ids.amount_residual_currency',
        'line_ids.payment_id.state',
        'line_ids.full_reconcile_id',
        'state')
    def _compute_amount(self):
        for move in self:
            total_untaxed, total_untaxed_currency = 0.0, 0.0
            total_tax, total_tax_currency = 0.0, 0.0
            total_residual, total_residual_currency = 0.0, 0.0
            total, total_currency = 0.0, 0.0

            for line in move.line_ids:
                if move.is_invoice(True):
                    # === Invoices ===
                    if line.display_type == 'tax' or (line.display_type == 'rounding' and line.tax_repartition_line_id):
                        # Tax amount.
                        total_tax += line.balance
                        total_tax_currency += line.amount_currency
                        total += line.balance
                        total_currency += line.amount_currency
                    elif line.display_type in ('product', 'rounding'):
                        # Untaxed amount.
                        total_untaxed += line.balance
                        total_untaxed_currency += line.amount_currency
                        total += line.balance
                        total_currency += line.amount_currency
                    elif line.display_type == 'payment_term':
                        # Residual amount.
                        total_residual += line.amount_residual
                        total_residual_currency += line.amount_residual_currency
                else:
                    # === Miscellaneous journal entry ===
                    if line.debit:
                        total += line.balance
                        total_currency += line.amount_currency

            sign = move.direction_sign
            move.amount_untaxed = sign * total_untaxed_currency
            move.amount_tax = sign * total_tax_currency
            move.amount_total = sign * total_currency
            move.amount_residual = -sign * total_residual_currency
            move.amount_untaxed_signed = -total_untaxed
            move.amount_tax_signed = -total_tax
            move.amount_total_signed = abs(total) if move.move_type == 'entry' else -total
            move.amount_residual_signed = total_residual
            move.amount_total_in_currency_signed = abs(move.amount_total) if move.move_type == 'entry' else -(sign * move.amount_total)