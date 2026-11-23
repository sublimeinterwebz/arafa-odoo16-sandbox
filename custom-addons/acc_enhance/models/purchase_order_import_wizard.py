import base64
import io
import xlsxwriter
from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    import openpyxl
except ImportError:
    openpyxl = None

try:
    import xlrd
except ImportError:
    xlrd = None


class PurchaseOrderImportLinesWizard(models.TransientModel):
    _name = 'purchase.order.import.lines.wizard'
    _description = 'Import Purchase Order Lines from Excel'

    purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        required=True,
        readonly=True,
    )
    action_type = fields.Selection(
        [
            ('download', 'Download Excel Template'),
            ('upload', 'Upload Filled Excel'),
        ],
        string='Action',
        default='upload',
        required=True,
    )
    excel_file = fields.Binary(string='Excel File (.xlsx / .xls)')
    excel_filename = fields.Char(string='Filename')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('unmatched', 'Unmatched Products'),
        ],
        default='draft',
        readonly=True,
    )
    imported_count = fields.Integer(string='Imported Lines Count', readonly=True)
    unmatched_count = fields.Integer(string='Unmatched Products Count', readonly=True)
    unmatched_summary = fields.Text(string='Unmatched Barcodes', readonly=True)
    unmatched_products_file = fields.Binary(string='Unmatched Products Excel', readonly=True)
    unmatched_products_filename = fields.Char(string='Unmatched Products Filename', readonly=True)

    @staticmethod
    def _clean_barcode(val):
        if val is None or val is False:
            return ''
        if isinstance(val, float):
            if val.is_integer():
                return str(int(val)).strip()
            return str(val).strip()
        return str(val).strip()

    @staticmethod
    def _to_float(val, default=0.0):
        if val is None or val == '' or val is False:
            return default
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    def _read_excel_rows(self):
        self.ensure_one()
        if not self.excel_file:
            raise UserError(_('Please upload an Excel file first.'))

        raw = base64.b64decode(self.excel_file)
        filename = (self.excel_filename or '').lower()

        rows = []
        if filename.endswith('.xls') and not filename.endswith('.xlsx'):
            if not xlrd:
                raise UserError(_('xlrd library is not installed on the server. Please upload a .xlsx file.'))
            book = xlrd.open_workbook(file_contents=raw)
            sheet = book.sheet_by_index(0)
            for r in range(sheet.nrows):
                rows.append([sheet.cell_value(r, c) for c in range(sheet.ncols)])
        else:
            if openpyxl:
                wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
                ws = wb.active
                for row in ws.iter_rows(values_only=True):
                    rows.append(list(row))
            elif xlrd:
                book = xlrd.open_workbook(file_contents=raw)
                sheet = book.sheet_by_index(0)
                for r in range(sheet.nrows):
                    rows.append([sheet.cell_value(r, c) for c in range(sheet.ncols)])
            else:
                raise UserError(_('Neither openpyxl nor xlrd is installed on the server to read Excel files.'))

        if len(rows) < 2:
            raise UserError(_('The uploaded Excel file has no data rows.'))

        headers = [str(h or '').strip().lower() for h in rows[0]]
        col_map = {}
        aliases = {
            'barcode': ('barcode', 'bar code', 'product barcode'),
            'name': ('product name', 'products name', 'name', 'product', 'description'),
            'qty': ('quantity', 'qty', 'count', 'product_qty'),
            'price': ('price', 'unit price', 'purchase price', 'price_unit', 'cost'),
        }
        for key, names in aliases.items():
            for idx, h in enumerate(headers):
                if h in names:
                    col_map[key] = idx
                    break

        if 'barcode' not in col_map:
            raise UserError(_('The Excel file must contain a "Barcode" column. Please download and use the template.'))

        parsed = []
        for row_idx, row in enumerate(rows[1:], start=2):
            if not any(cell not in (None, '', False) for cell in row):
                continue
            barcode = self._clean_barcode(row[col_map['barcode']] if col_map['barcode'] < len(row) else '')
            if not barcode:
                raise UserError(_('Row %s has an empty Barcode cell. Every row must have a Barcode.') % row_idx)

            def get_val(key, default=''):
                idx = col_map.get(key)
                if idx is None or idx >= len(row) or row[idx] is None:
                    return default
                return row[idx]

            parsed.append({
                'row_num': row_idx,
                'barcode': barcode,
                'name': str(get_val('name', '')).strip(),
                'qty': self._to_float(get_val('qty', 1.0), default=1.0),
                'price': get_val('price', None),
            })

        if not parsed:
            raise UserError(_('No valid product rows were found in the uploaded Excel file.'))

        return parsed

    def action_download_template(self):
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('PO Lines Template')

        header_fmt = workbook.add_format({
            'bold': True,
            'bg_color': '#D9E1F2',
            'border': 1,
            'align': 'center',
        })
        text_fmt = workbook.add_format({'num_format': '@'})
        num_fmt = workbook.add_format({'num_format': '#,##0.00'})

        headers = [
            'Barcode',
            'Product Name',
            'Quantity',
            'Price',
        ]
        widths = [24, 34, 16, 16]
        for col, (header, width) in enumerate(zip(headers, widths)):
            sheet.write(0, col, header, header_fmt)
            if col == 0:
                sheet.set_column(col, col, width, text_fmt)
            elif col in (2, 3):
                sheet.set_column(col, col, width, num_fmt)
            else:
                sheet.set_column(col, col, width)

        # Quick instructions sheet
        info = workbook.add_worksheet('Instructions')
        info.set_column(0, 0, 24)
        info.set_column(1, 1, 72)
        info.write(0, 0, 'Column', header_fmt)
        info.write(0, 1, 'Description', header_fmt)
        notes = [
            ('Barcode (Required)', 'Exact barcode of the product variant in Odoo (product.product).'),
            ('Product Name (Optional)', 'Used to pre-fill Name in the unmatched products Excel if the barcode does not exist in product.product.'),
            ('Quantity (Required)', 'Quantity to order (defaults to 1 if left blank).'),
            ('Price (Optional)', 'Purchase unit price (defaults to product Cost if left blank; also pre-fills Cost for unmatched products).'),
        ]
        for r, (col_name, desc) in enumerate(notes, start=1):
            info.write(r, 0, col_name)
            info.write(r, 1, desc)

        workbook.close()
        output.seek(0)

        attachment = self.env['ir.attachment'].create({
            'name': 'PO_Lines_Import_Template.xlsx',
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

    def _build_unmatched_products_excel(self, unmatched_rows):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Products to Import')

        header_fmt = workbook.add_format({
            'bold': True,
            'bg_color': '#FCE4D6',
            'border': 1,
            'align': 'center',
        })
        text_fmt = workbook.add_format({'num_format': '@'})
        num_fmt = workbook.add_format({'num_format': '#,##0.00'})

        # Headers match Odoo's native product.product Excel import field labels
        headers = [
            'Barcode',
            'Name',
            'Product Category',
            'Unit of Measure',
            'Cost',
            'Tracking',
            'Local Barcode',
            'Sales Price',
        ]
        widths = [24, 34, 22, 18, 14, 22, 16, 14]
        for col, (header, width) in enumerate(zip(headers, widths)):
            sheet.write(0, col, header, header_fmt)
            sheet.set_column(col, col, width)

        seen = set()
        row_idx = 1
        for item in unmatched_rows:
            barcode = item['barcode']
            if barcode in seen:
                continue
            seen.add(barcode)

            cost = self._to_float(item['price'], default=0.0)
            sheet.write_string(row_idx, 0, barcode, text_fmt)
            sheet.write(row_idx, 1, item['name'] or barcode)
            sheet.write(row_idx, 2, 'All')
            sheet.write(row_idx, 3, 'Units')
            sheet.write_number(row_idx, 4, cost, num_fmt)
            sheet.write(row_idx, 5, 'No Tracking')
            sheet.write_boolean(row_idx, 6, False)
            sheet.write_number(row_idx, 7, 0.0, num_fmt)
            row_idx += 1

        # Sheet 2: Product Categories with External IDs
        cat_sheet = workbook.add_worksheet('Categories')
        cat_header_fmt = workbook.add_format({
            'bold': True,
            'bg_color': '#D9E1F2',
            'border': 1,
            'align': 'center',
        })
        cat_sheet.write(0, 0, 'External ID', cat_header_fmt)
        cat_sheet.write(0, 1, 'Category', cat_header_fmt)
        cat_sheet.set_column(0, 0, 38, text_fmt)
        cat_sheet.set_column(1, 1, 42)

        categories = self.env['product.category'].search([], order='complete_name asc')
        cat_ext_ids = categories.sudo().export_data(['id']).get('datas', []) if categories else []
        for idx, (cat, ext_row) in enumerate(zip(categories, cat_ext_ids), start=1):
            ext_id = ext_row[0] if ext_row else ''
            cat_sheet.write_string(idx, 0, ext_id, text_fmt)
            cat_sheet.write(idx, 1, cat.complete_name or cat.name or '')

        # Sheet 3: Units of Measure with External IDs
        uom_sheet = workbook.add_worksheet('UoM')
        uom_sheet.write(0, 0, 'External ID', cat_header_fmt)
        uom_sheet.write(0, 1, 'Unit of Measure', cat_header_fmt)
        uom_sheet.write(0, 2, 'UoM Category', cat_header_fmt)
        uom_sheet.set_column(0, 0, 38, text_fmt)
        uom_sheet.set_column(1, 1, 28)
        uom_sheet.set_column(2, 2, 28)

        uoms = self.env['uom.uom'].search([], order='category_id, name')
        uom_ext_ids = uoms.sudo().export_data(['id']).get('datas', []) if uoms else []
        for idx, (uom, ext_row) in enumerate(zip(uoms, uom_ext_ids), start=1):
            ext_id = ext_row[0] if ext_row else ''
            uom_sheet.write_string(idx, 0, ext_id, text_fmt)
            uom_sheet.write(idx, 1, uom.name or '')
            uom_sheet.write(idx, 2, uom.category_id.name or '')

        workbook.close()
        output.seek(0)
        data = base64.b64encode(output.read())
        output.close()
        return data, len(seen)

    def action_import_lines(self):
        self.ensure_one()
        po = self.purchase_order_id
        if po.state not in ('draft', 'sent'):
            raise UserError(_('You can only import PO lines while the Purchase Order is in RFQ / RFQ Sent state.'))

        parsed_rows = self._read_excel_rows()
        barcodes = list({r['barcode'] for r in parsed_rows})

        products = self.env['product.product'].search([('barcode', 'in', barcodes)])
        product_by_barcode = {p.barcode.strip(): p for p in products if p.barcode}

        matched_rows = [r for r in parsed_rows if r['barcode'] in product_by_barcode]
        unmatched_rows = [r for r in parsed_rows if r['barcode'] not in product_by_barcode]

        # Import all matched rows into the Purchase Order right away
        if matched_rows:
            po_line_model = self.env['purchase.order.line']
            date_planned = po.date_planned or fields.Datetime.now()
            vals_list = []
            for row in matched_rows:
                product = product_by_barcode[row['barcode']]
                price_unit = (
                    self._to_float(row['price'], default=product.standard_price)
                    if row['price'] not in (None, '')
                    else product.standard_price
                )
                taxes = product.supplier_taxes_id.filtered(lambda t: t.company_id == po.company_id)
                if po.fiscal_position_id:
                    taxes = po.fiscal_position_id.map_tax(taxes)

                vals_list.append({
                    'order_id': po.id,
                    'product_id': product.id,
                    'barcode_lookup': row['barcode'],
                    'name': product.display_name,
                    'product_qty': row['qty'],
                    'product_uom': (product.uom_po_id or product.uom_id).id,
                    'price_unit': price_unit,
                    'date_planned': date_planned,
                    'taxes_id': [(6, 0, taxes.ids)],
                })

            po_line_model.create(vals_list)
            po.write({})

        if unmatched_rows:
            unmatched_data, unmatched_count = self._build_unmatched_products_excel(unmatched_rows)
            unique_unmatched = sorted({r['barcode'] for r in unmatched_rows})
            filename = f"Unmatched_Products_{po.name}.xlsx"
            self.write({
                'state': 'unmatched',
                'imported_count': len(matched_rows),
                'unmatched_count': unmatched_count,
                'unmatched_summary': ', '.join(unique_unmatched),
                'unmatched_products_file': unmatched_data,
                'unmatched_products_filename': filename,
            })

            # Also log unmatched barcodes & attach the Excel on the PO chatter
            attachment = self.env['ir.attachment'].create({
                'name': filename,
                'type': 'binary',
                'datas': unmatched_data,
                'res_model': 'purchase.order',
                'res_id': po.id,
                'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            })
            po.message_post(
                body=_(
                    'PO Lines Import: %(imported)s matched line(s) imported. '
                    '%(unmatched)s barcode(s) were not found in Product Variants: %(barcodes)s'
                ) % {
                    'imported': len(matched_rows),
                    'unmatched': unmatched_count,
                    'barcodes': ', '.join(unique_unmatched),
                },
                attachment_ids=[attachment.id],
            )

            view_id = self.env.ref('acc_enhance.view_purchase_order_import_lines_wizard_form').id
            return {
                'name': _('Import PO Lines'),
                'type': 'ir.actions.act_window',
                'res_model': self._name,
                'res_id': self.id,
                'view_id': view_id,
                'views': [(view_id, 'form')],
                'view_mode': 'form',
                'target': 'new',
            }

        return {'type': 'ir.actions.act_window_close'}

    def action_download_unmatched_products(self):
        self.ensure_one()
        if not self.unmatched_products_file:
            raise UserError(_('No unmatched products file is available to download.'))

        attachment = self.env['ir.attachment'].create({
            'name': self.unmatched_products_filename or 'Unmatched_Products.xlsx',
            'type': 'binary',
            'datas': self.unmatched_products_file,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
