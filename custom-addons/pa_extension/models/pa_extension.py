from odoo import models, fields, api
from odoo.tools import frozendict
from odoo.tools.float_utils import float_round
from odoo.tools import float_is_zero


class PA_extension(models.Model):
    _inherit = 'product.attribute'
    quantifiable = fields.Boolean(string="Quantifiable", default=False)

class PAV_extension(models.Model):
    _inherit = 'product.attribute.value'
    name_b = fields.Char(string="Name", default='new', required=True)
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
    qf_value = fields.Float(string='Quantity Factor', compute='_compute_qf_value',store= True, default = 1)
    unit_price = fields.Float(string='Unit Price', compute = '_compute_unit_price', store=True)
    is_quantifiable = fields.Boolean(string="Is Quantifiable", compute="_compute_is_quantifiable", store=True)
    tq = fields.Float(string='TQ', compute='_compute_q', store = True)
    tq_sales = fields.Float(string='TQ Sales', compute='_compute_q_s', store = False)
    tq_forecast = fields.Float(string='TQ Forecast', compute='_compute_q_f', store = False)
    
    @api.depends('qf_value', 'virtual_available')
    def _compute_q_f(self):
        for record in self:
            record.tq_forecast = record.virtual_available * record.qf_value

    @api.depends('qf_value', 'sales_count')
    def _compute_q_s(self):
        for record in self:
            record.tq_sales = record.sales_count * record.qf_value

    @api.depends('qf_value', 'qty_available')
    def _compute_q(self):
        for record in self:
            record.tq = record.qty_available * record.qf_value

    @api.depends('product_tmpl_id.attribute_line_ids.attribute_id.quantifiable')
    def _compute_is_quantifiable(self):
        for product in self:
            # Check if the product's template has any quantifiable attributes
            product.is_quantifiable = any(
                line.attribute_id.quantifiable 
                for line in product.product_tmpl_id.attribute_line_ids
            )

    @api.depends('product_template_attribute_value_ids.product_attribute_value_id.qf' ,'purchase_ok')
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
    quantity = fields.Float(string='Count')
    barcode_lookup = fields.Char(string="Barcode", help="Scan a product barcode to add it to the invoice lines.")

    @api.onchange('barcode_lookup')
    def _onchange_barcode_lookup(self):
        if self.barcode_lookup:
            # First, try to find the product by barcode
            product = self.env['product.product'].search([('barcode', '=', self.barcode_lookup)], limit=1)
            
            # If no product found by barcode, try to find by lot/serial number
            if not product:
                lot = self.env['stock.lot'].search([('name', '=', self.barcode_lookup)], limit=1)
                if lot:
                    product = lot.product_id
                   # self.lot_id = lot.id  # Set the lot/serial number

            # If a product is found by either method, set it on the line
            if product:
                self.product_id = product.id
                self.quantity = 1  # Default quantity, adjust as needed
                #self.barcode_lookup = False  # Clear the lookup field after use
            else:
                # Show a warning if no product or lot/serial is found
                self.barcode_lookup = False
                return {
                    'warning': {
                        'title': "Product Not Found",
                        'message': "No product found with this barcode or serial number.",
                    }
                }
   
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

    def _convert_to_tax_base_line_dict(self):
        res = super()._convert_to_tax_base_line_dict()
        # Multiply price_unit by qf_value
        res['price_unit'] *= self.qf_value
        return res
  
#############################################################################################################################################################
class AccountMove_QF(models.Model):
    _inherit = "account.move"

def _compute_tax_totals(self):
    """ Computed field used for custom widget's rendering.
        Only set on invoices.
    """
    for move in self:
        if move.is_invoice(include_receipts=True):
            # Update base_lines to include `qf_value` in calculation
            base_lines = move.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
            base_line_values_list = [
                {
                    **line._convert_to_tax_base_line_dict(),
                    'price_unit': line.price_unit * line.qf_value  # Adjusted to include qf_value
                }
                for line in base_lines
            ]
            sign = move.direction_sign
            
            if move.id:
                # Include early payment discount lines with `qf_value` applied to reduce tax
                base_line_values_list += [
                    {
                        **line._convert_to_tax_base_line_dict(),
                        'handle_price_include': False,
                        'quantity': 1.0,
                        'price_unit': sign * line.amount_currency * line.qf_value,  # Adjusted with qf_value
                    }
                    for line in move.line_ids.filtered(lambda line: line.display_type == 'epd')
                ]

            kwargs = {
                'base_lines': base_line_values_list,
                'currency': move.currency_id or move.journal_id.currency_id or move.company_id.currency_id,
            }

            if move.id:
                kwargs['tax_lines'] = [
                    line._convert_to_tax_line_dict()
                    for line in move.line_ids.filtered(lambda line: line.display_type == 'tax')
                ]
            else:
                # If invoice is not stored, simulate early payment discount lines with `qf_value`
                epd_aggregated_values = {}
                for base_line in base_lines:
                    if not base_line.epd_needed:
                        continue
                    for grouping_dict, values in base_line.epd_needed.items():
                        epd_values = epd_aggregated_values.setdefault(grouping_dict, {'price_subtotal': 0.0})
                        epd_values['price_subtotal'] += values['price_subtotal'] * base_line.qf_value  # Adjusted with qf_value

                for grouping_dict, values in epd_aggregated_values.items():
                    taxes = None
                    if grouping_dict.get('tax_ids'):
                        taxes = self.env['account.tax'].browse(grouping_dict['tax_ids'][0][2])

                    kwargs['base_lines'].append(self.env['account.tax']._convert_to_tax_base_line_dict(
                        None,
                        partner=move.partner_id,
                        currency=move.currency_id,
                        taxes=taxes,
                        price_unit=values['price_subtotal'],
                        quantity=1.0,
                        account=self.env['account.account'].browse(grouping_dict['account_id']),
                        analytic_distribution=values.get('analytic_distribution'),
                        price_subtotal=values['price_subtotal'],
                        is_refund=move.move_type in ('out_refund', 'in_refund'),
                        handle_price_include=False,
                        extra_context={'_extra_grouping_key_': 'epd'},
                    ))
            
            move.tax_totals = self.env['account.tax']._prepare_tax_totals(**kwargs)

            if move.invoice_cash_rounding_id:
                rounding_amount = move.invoice_cash_rounding_id.compute_difference(move.currency_id, move.tax_totals['amount_total'])
                totals = move.tax_totals
                totals['display_rounding'] = True
                if rounding_amount:
                    if move.invoice_cash_rounding_id.strategy == 'add_invoice_line':
                        totals['rounding_amount'] = rounding_amount
                        totals['formatted_rounding_amount'] = formatLang(self.env, totals['rounding_amount'], currency_obj=move.currency_id)
                        totals['amount_total_rounded'] = totals['amount_total'] + rounding_amount
                        totals['formatted_amount_total_rounded'] = formatLang(self.env, totals['amount_total_rounded'], currency_obj=move.currency_id)
                    elif move.invoice_cash_rounding_id.strategy == 'biggest_tax':
                        if totals['subtotals_order']:
                            max_tax_group = max((
                                tax_group
                                for tax_groups in totals['groups_by_subtotal'].values()
                                for tax_group in tax_groups
                            ), key=lambda tax_group: tax_group['tax_group_amount'])
                            max_tax_group['tax_group_amount'] += rounding_amount
                            max_tax_group['formatted_tax_group_amount'] = formatLang(self.env, max_tax_group['tax_group_amount'], currency_obj=move.currency_id)
                            totals['amount_total'] += rounding_amount
                            totals['formatted_amount_total'] = formatLang(self.env, totals['amount_total'], currency_obj=move.currency_id)
        else:
            # Non-invoice moves don't support that field (because of multicurrency: all lines of the invoice share the same currency)
            move.tax_totals = None

########################################################################################################################################################################################################################

class ReportInvoiceWithPayment(models.AbstractModel):
    _name = 'report.account.report_invoice_with_payments'
    _description = 'Account report with payment lines'
    _inherit = 'report.account.report_invoice'

    @api.model
    def _get_report_values(self, docids, data=None):
        # Call the super to get the base report values
        rslt = super()._get_report_values(docids, data)

        # Add the TQ values if necessary
        invoices = self.env['account.move'].browse(docids)
        for invoice in invoices:
            for line in invoice.invoice_line_ids:
                line.tq = line.quantity * line.qf_value  # Assuming TQ is quantity * qf_value

        rslt.update({
            'docs': invoices,  # Pass the invoice records, now including TQ values
            'report_type': data.get('report_type') if data else ''
        })
        return rslt

########################################################################################################################################################################################################################

class ProductQF(models.Model):
    _inherit = 'stock.quant'
    qf_value = fields.Float(string="QF", related="product_id.qf_value", store=True)
    is_quant = fields.Boolean(string="is_QF", related="product_id.is_quantifiable", store=True)
    tqt = fields.Float(string='TQ', compute='_compute_tqt', store = True)

    @api.depends('qf_value', 'quantity')
    def _compute_tqt(self):
        for record in self:
            record.tqt = record.quantity * record.qf_value


########################################################################################################################################################################################################################
class ProductTemplate(models.Model):
    _inherit = 'product.template'
    
    @api.depends(
    'product_variant_ids.qty_available',
    'product_variant_ids.virtual_available',
    'product_variant_ids.incoming_qty',
    'product_variant_ids.outgoing_qty',
    'product_variant_ids.qf_value',
    )
    def _compute_quantities(self):
        res = self._compute_quantities_dict()
        for template in self:
            template.qty_available = res[template.id]['qty_available']
            template.virtual_available = res[template.id]['virtual_available']
            template.incoming_qty = res[template.id]['incoming_qty']
            template.outgoing_qty = res[template.id]['outgoing_qty']

    def _compute_quantities_dict(self):
        # Read the relevant fields for all product variants
        variants_available = {
            p['id']: p for p in self.product_variant_ids._origin.read(
                ['qty_available', 'virtual_available', 'incoming_qty', 'outgoing_qty', 'qf_value']
            )
        }
        prod_available = {}
        for template in self:
            qty_available = 0
            virtual_available = 0
            incoming_qty = 0
            outgoing_qty = 0
            for p in template.product_variant_ids._origin:
                # Get the quantities and qf_value for each variant
                qty = variants_available[p.id]["qty_available"] * (variants_available[p.id]["qf_value"] or 1.0)
                virtual_qty = variants_available[p.id]["virtual_available"] * (variants_available[p.id]["qf_value"] or 1.0)
                incoming = variants_available[p.id]["incoming_qty"]
                outgoing = variants_available[p.id]["outgoing_qty"]

                # Sum the quantities for the template
                qty_available += qty
                virtual_available += virtual_qty
                incoming_qty += incoming
                outgoing_qty += outgoing
            prod_available[template.id] = {
                "qty_available": qty_available,
                "virtual_available": virtual_available,
                "incoming_qty": incoming_qty,
                "outgoing_qty": outgoing_qty,
            }
        return prod_available

    @api.depends('product_variant_ids.sales_count', 'product_variant_ids.qf_value')
    def _compute_sales_count(self):
        for product in self:
            total_sales_count = 0.0
            for variant in product.with_context(active_test=False).product_variant_ids:
                # Multiply the sales_count by qf_value (defaulting to 1.0 if qf_value is not set)
                total_sales_count += variant.sales_count * (variant.qf_value or 1.0)
            # Apply rounding based on the product's unit of measure
            product.sales_count = float_round(total_sales_count, precision_rounding=product.uom_id.rounding)


    def _compute_purchased_product_qty(self):
        for template in self:
            total_purchased_qty = 0.0
            for variant in template.product_variant_ids:
                # Multiply purchased_product_qty by qf_value (defaulting to 1.0 if qf_value is not set)
                total_purchased_qty += variant.purchased_product_qty * (variant.qf_value or 1.0)
            # Apply rounding based on the product's unit of measure
            template.purchased_product_qty = float_round(total_purchased_qty, precision_rounding=template.uom_id.rounding)

######################################################################################################################################

class PO_SO_QF(models.Model):
    _inherit = 'purchase.order.line'
    qf_value = fields.Float (string = "Quantity Factor", related="product_id.qf_value", store=True)
    tq = fields.Float(compute='_compute_tq', store=True, string="TQ")
    product_qty = fields.Float(string='Count')
    barcode_lookup = fields.Char(string="Barcode", help="Scan a product barcode to add it to the invoice lines.")

######################################################################################################################################

class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    barcode_lookup = fields.Char(string="Barcode Lookup", help="Enter a product barcode to look it up.")

    @api.onchange('barcode_lookup')
    def _onchange_barcode_lookup(self):
        """
        When a barcode is entered, find the corresponding product and set it.
        """
        if self.barcode_lookup:
            product = self.env['product.product'].search([('barcode', '=', self.barcode_lookup)], limit=1)
            if product:
                self.product_id = product.id
                self.name = product.display_name
                self.price_unit = product.standard_price  # Optional: Set the price based on the product
                self.product_qty = 1
                #self.barcode_lookup = False  # Clear the field after setting the product
            else:
                self.barcode_lookup = False  # Reset if no product is found
                return {
                    'warning': {
                        'title': "Product Not Found",
                        'message': f"No product found with barcode '{self.barcode_lookup}'",
                    }
                }

    @api.depends('product_qty', 'qf_value')
    def _compute_tq(self):
        for line in self:
            line.tq = line.product_qty * line.qf_value

    def _convert_to_tax_base_line_dict(self):
        """ Convert the current record to a dictionary in order to use the generic taxes computation method
        defined on account.tax.

        :return: A python dictionary.
        """
        self.ensure_one()
        return self.env['account.tax']._convert_to_tax_base_line_dict(
            self,
            partner=self.order_id.partner_id,
            currency=self.order_id.currency_id,
            product=self.product_id,
            taxes=self.taxes_id,
            price_unit=self.price_unit,
            quantity=self.tq,
            price_subtotal=self.price_subtotal,
        )
###################################################################################################################################################

class StockMove_QF(models.Model):
    _inherit = 'stock.move'

    qf_value = fields.Float (string = "Quantity Factor", related="product_id.qf_value", store=True)
    tq = fields.Float(compute='_compute_tq', store=True, string="TQ")

    @api.depends('quantity_done', 'qf_value')
    def _compute_tq(self):
        for line in self:
            line.tq = line.quantity_done * line.qf_value

    def _get_in_svl_vals(self, forced_quantity):
        svl_vals_list = []
        for move in self:
            move = move.with_company(move.company_id)
            valued_move_lines = move._get_in_move_lines()
            valued_quantity = 0
            
            # Calculate total quantity with qf_value consideration
            for valued_move_line in valued_move_lines:
                # Multiply qty_done by qf_value to adjust the quantity for the SVL
                qf_value = valued_move_line.product_id.qf_value  # Assuming qf_value is a field in the product
                qty_adjusted = valued_move_line.product_uom_id._compute_quantity(valued_move_line.qty_done, move.product_id.uom_id) * qf_value
                valued_quantity += qty_adjusted
            
            # Determine the unit cost
            unit_cost = move.product_id.standard_price
            if move.product_id.cost_method != 'standard':
                unit_cost = abs(move._get_price_unit())  # May be negative (i.e., decrease an out move).
            
            # Prepare the stock valuation layer values
            svl_vals = move.product_id._prepare_in_svl_vals(forced_quantity or valued_quantity, unit_cost)
            svl_vals.update(move._prepare_common_svl_vals())

            if forced_quantity:
                svl_vals['description'] = 'Correction of %s (modification of past move)' % (move.picking_id.name or move.name)
            
            svl_vals_list.append(svl_vals)
        
        return svl_vals_list

    def _create_out_svl(self, forced_quantity=None):
        svl_vals_list = []
        for move in self:
            move = move.with_company(move.company_id)
            valued_move_lines = move._get_out_move_lines()
            valued_quantity = 0
            for valued_move_line in valued_move_lines:
                # Multiply qty_done by qf_value for each line
                line_quantity = valued_move_line.product_uom_id._compute_quantity(valued_move_line.qty_done, move.product_id.uom_id)
                if hasattr(move.product_id, 'qf_value') and move.product_id.qf_value:
                    line_quantity *= move.product_id.qf_value  # Multiply by qf_value

                # Sum the adjusted quantities
                valued_quantity += line_quantity

            # If forced_quantity is provided, use it. Otherwise, use the computed valued_quantity.
            quantity_to_value = forced_quantity or valued_quantity

            if float_is_zero(quantity_to_value, precision_rounding=move.product_id.uom_id.rounding):
                continue

            # Prepare the SVL values with adjusted unit cost, incorporating qf_value
            unit_cost = move.product_id.standard_price
            if move.product_id.cost_method != 'standard':
                unit_cost = abs(move._get_price_unit())  # May be negative (i.e. decrease an out move).
            
            # Adjust the unit cost if needed based on qf_value
            if hasattr(move.product_id, 'qf_value') and move.product_id.qf_value:
                unit_cost *= move.product_id.qf_value  # Multiply the unit cost by qf_value

            svl_vals = move.product_id._prepare_out_svl_vals(quantity_to_value, move.company_id)
            svl_vals.update(move._prepare_common_svl_vals())

            if forced_quantity:
                svl_vals['description'] = 'Correction of %s (modification of past move)' % (move.picking_id.name or move.name)

            # Append the rounding adjustment to the description, if any
            svl_vals['description'] += svl_vals.pop('rounding_adjustment', '')

            # Add the adjusted SVL values to the list
            svl_vals_list.append(svl_vals)

        # Create the stock valuation layers from the collected values
        return self.env['stock.valuation.layer'].sudo().create(svl_vals_list)
