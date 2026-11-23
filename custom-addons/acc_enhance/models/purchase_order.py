import io
import base64
import xlsxwriter
from odoo import models, fields, _, api
from odoo.exceptions import UserError

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def action_open_import_po_lines_wizard(self):
        self.ensure_one()
        if self.state not in ('draft', 'sent'):
            raise UserError(_('You can only import PO lines on non-confirmed Purchase Orders (RFQ / RFQ Sent).'))
        return {
            'name': _('Import PO Lines'),
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order.import.lines.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_purchase_order_id': self.id,
            },
        }

    def action_export_grouped_products_excel(self):
        self.ensure_one()
        self.write({})
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet(_('Grouped Products'))

        # Formats
        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#E9ECEF', 'border': 1})
        money_fmt = workbook.add_format({'num_format': '#,##0.00'})

        headers = [
            _('External ID'), 
            _('Barcode'), 
            _('Category'), 
            _('Product Name'), 
            _('Purchase Price'), 
            _('Product Discount'), 
            _('Sale Price'),
            _('Price After Discount')
        ]
        
        for col, header in enumerate(headers):
            sheet.write(0, col, header, header_fmt)

        row = 1
        for line in self.grouped_line_ids:
            tmpl = line.product_template_id 
            
            # --- CRITICAL FIX FOR EXTERNAL ID ---
            # export_data(['id']) returns [['__export__.product_template_123']]
            # It creates the ID if it doesn't exist.
            res = tmpl.export_data(['id'])
            ext_id = res['datas'][0][0] if res.get('datas') else ''
            # ------------------------------------

            sheet.write(row, 0, ext_id)
            sheet.write(row, 1, tmpl.barcode or '')
            sheet.write(row, 2, tmpl.categ_id.name or '')
            sheet.write(row, 3, tmpl.name or '')
            sheet.write(row, 4, line.bprice or 0.0, money_fmt)
            sheet.write(row, 5, tmpl.product_discount or 0.0)
            sheet.write(row, 6, tmpl.list_price or 0.0, money_fmt)
            sheet.write(row, 7, tmpl.price_after_discount or 0.0, money_fmt)
            row += 1

        workbook.close()
        output.seek(0)

        file_name = f"Grouped_Export_{self.name}.xlsx"
        attachment = self.env['ir.attachment'].create({
            'name': file_name,
            'type': 'binary',
            'datas': base64.b64encode(output.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        output.close()

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    grouped_line_ids = fields.One2many(
        'purchase.order.line.grouped',
        'purchase_order_id',
        string='Grouped Lines',
        readonly=False
    )

    total_value = fields.Float(
        string="Untaxed Total",
        compute="_compute_total_value",
        store=False,
    )

    @api.depends('grouped_line_ids.bprice', 'grouped_line_ids.total_quantity')
    def _compute_total_value(self):
        for order in self:
            order.total_value = sum(line.bprice * line.total_quantity for line in order.grouped_line_ids)

    def action_group_lines(self):
        """Groups purchase order lines by product template without deleting existing records,
        preserving mirror field inputs.
        """
        for order in self:
            # 1. Calculate aggregated data from actual PO lines
            grouped_data = {}
            for line in order.order_line:
                if not line.product_id:
                    continue
                    
                tmpl_id = line.product_id.product_tmpl_id.id
                if tmpl_id not in grouped_data:
                    grouped_data[tmpl_id] = {
                        'total_quantity': 0.0,
                        'total_price': 0.0,
                        'variant_id': line.product_id.id, 
                    }
                
                tq_val = getattr(line, 'tq', 0.0)
                grouped_data[tmpl_id]['total_quantity'] += tq_val
                grouped_data[tmpl_id]['total_price'] += line.price_unit * tq_val

            # 2. Map existing grouped lines by their template ID to prevent unlinking them
            existing_grouped_lines = {
                line.product_template_id.id: line 
                for line in order.grouped_line_ids
            }

            templates_to_keep = set()

            # 3. Create or Update records intelligently
            for tmpl_id, data in grouped_data.items():
                templates_to_keep.add(tmpl_id)
                
                avg_price = data['total_price'] / data['total_quantity'] if data['total_quantity'] else 0.0
                
                values = {
                    'product_id': data['variant_id'],
                    'bprice': avg_price,
                    'total_quantity': data['total_quantity'],
                }

                if tmpl_id in existing_grouped_lines:
                    # UPDATE existing record: This keeps the record alive, preserving your typed 'bprice_mirror_po'
                    existing_grouped_lines[tmpl_id].write(values)
                else:
                    # CREATE a brand new record only if it didn't exist before
                    values.update({
                        'purchase_order_id': order.id,
                        'product_template_id': tmpl_id,
                    })
                    self.env['purchase.order.line.grouped'].create(values)

            # 4. Clean up any stale grouped lines whose templates are no longer present on the PO
            for stale_tmpl_id, grouped_line in existing_grouped_lines.items():
                if stale_tmpl_id not in templates_to_keep:
                    grouped_line.unlink()

        return True
                
    @api.model
    def create(self, vals):
        # Create the purchase order record
        order = super(PurchaseOrder, self).create(vals)
        
        # Call the method to group lines only if the state is 'draft'
        if order.state == 'draft':
            order.action_group_lines()
        
        return order

    def write(self, vals):
        # Call the original write method
        result = super(PurchaseOrder, self).write(vals)

        # Check if the state is 'draft' either in vals or current state
        if ('state' in vals and vals['state'] == 'draft') or (self.state == 'draft'):
            self.action_group_lines()

        return result

    def update_purchase_order_lines(self):
        """Update the price_unit of related purchase.order.line records for each grouped line,
        reset bprice_mirror to 0, and call action_group_lines.
        """
        self.flush_recordset()

        for po in self:
            if not po.grouped_line_ids:
                continue

            # 1. Map product templates to their new prices, strictly ignoring 0.0 or False values
            template_prices = {}
            for grouped_line in po.grouped_line_ids:
                if not grouped_line.product_template_id:
                    raise UserError(f"Product Template is missing for grouped line ID {grouped_line.id}.")
                
                # This ensures we completely ignore 0.0, None, or False
                if grouped_line.bprice_mirror: 
                    template_prices[grouped_line.product_template_id.id] = grouped_line.bprice_mirror

            # If no prices were changed on this specific PO, skip everything for it completely
            if not template_prices:
                continue

            # 2. Fetch ONLY the matching purchase order lines that need an update
            related_lines = self.env['purchase.order.line'].search([
                ('order_id', '=', po.id),
                ('product_template_id', 'in', list(template_prices.keys())),
            ])

            if not related_lines:
                raise UserError("No matching purchase order lines found for the grouped templates.")

            # 3. Update the prices line by line (since prices differ per template)
            for line in related_lines:
                new_price = template_prices.get(line.product_template_id.id)
                if new_price:
                    line.write({'price_unit': new_price})

            # 4. Execute action_group_lines IMMEDIATELY for this PO before resetting mirrors
            if hasattr(po, 'action_group_lines'):
                po.action_group_lines()

            # 5. Reset bprice_mirror to zero ONLY for the lines we actually processed
            po.grouped_line_ids.filtered(lambda l: l.product_template_id.id in template_prices).write({'bprice_mirror': 0.0})

        # Note: If action_group_lines returns an action dictionary (like opening a window), 
        # you can capture and return it. For single record views, returning True is standard.
        return True
    
    def button_confirm(self):
        for order in self:
            # Check if the order state is 'draft', 'sent', or 'review'
            if order.state not in ['draft', 'sent']:
                continue
            
            # Validate analytic distribution for order lines
            order.order_line._validate_analytic_distribution()
            
            # Update purchase order lines
            #order.update_purchase_order_lines()  # Call the new method here
            
            # Add supplier to the product
            order._add_supplier_to_product()
            
            # Deal with double validation process
            if order._approval_allowed():
                order.button_approve()
            else:
                order.write({'state': 'to approve'})
            
            # Subscribe the partner to the message
            if order.partner_id not in order.message_partner_ids:
                order.message_subscribe([order.partner_id.id])
        
        return True

