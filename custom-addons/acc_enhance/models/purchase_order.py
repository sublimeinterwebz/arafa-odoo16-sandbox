import io
import base64
import xlsxwriter
from odoo import models, fields, _

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def action_export_grouped_products_excel(self):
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