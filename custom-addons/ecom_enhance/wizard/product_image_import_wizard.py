import base64
import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile

from odoo import models, fields, _
from odoo.exceptions import UserError

try:
    import openpyxl
except ImportError:
    openpyxl = None


def _col_letters_to_index(col_letters):
    """Convert Excel column letters (e.g. 'A' -> 0, 'Z' -> 25, 'AA' -> 26)."""
    idx = 0
    for ch in col_letters:
        idx = idx * 26 + (ord(ch.upper()) - ord('A') + 1)
    return idx - 1


def _read_xlsx_stdlib(raw_bytes):
    """
    Pure-Python .xlsx reader using only zipfile + ElementTree (zero external dependencies).
    Returns a list of rows (each row is a list of cell values).
    """
    ns_main = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = set(zf.namelist())

        # 1. Parse shared strings if present
        shared_strings = []
        if 'xl/sharedStrings.xml' in names:
            ss_root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
            for si in ss_root.findall(f'{ns_main}si'):
                parts = [t.text or '' for t in si.iter(f'{ns_main}t')]
                shared_strings.append(''.join(parts))

        # 2. Locate the first worksheet XML
        sheet_path = None
        if 'xl/workbook.xml' in names and 'xl/_rels/workbook.xml.rels' in names:
            wb_root = ET.fromstring(zf.read('xl/workbook.xml'))
            rels_root = ET.fromstring(zf.read('xl/_rels/workbook.xml.rels'))
            rid_to_target = {
                rel.attrib.get('Id'): rel.attrib.get('Target', '')
                for rel in rels_root
            }
            first_sheet = wb_root.find(f'.//{ns_main}sheet')
            if first_sheet is not None:
                rel_id = first_sheet.attrib.get(
                    '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
                )
                target = rid_to_target.get(rel_id, '')
                if target:
                    target = target.lstrip('/')
                    candidate = target if target.startswith('xl/') else f'xl/{target}'
                    if candidate in names:
                        sheet_path = candidate

        if not sheet_path:
            if 'xl/worksheets/sheet1.xml' in names:
                sheet_path = 'xl/worksheets/sheet1.xml'
            else:
                sheet_candidates = sorted(
                    n for n in names if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')
                )
                if not sheet_candidates:
                    raise UserError(_("No worksheet found inside the uploaded .xlsx file."))
                sheet_path = sheet_candidates[0]

        # 3. Parse worksheet rows preserving column indices for sparse cells
        ws_root = ET.fromstring(zf.read(sheet_path))
        rows = []
        for row_el in ws_root.findall(f'.//{ns_main}sheetData/{ns_main}row'):
            row_cells = {}
            max_col = -1
            next_col = 0
            for c_el in row_el.findall(f'{ns_main}c'):
                ref = c_el.attrib.get('r', '')
                m = re.match(r'^([A-Za-z]+)', ref)
                col_idx = _col_letters_to_index(m.group(1)) if m else next_col
                next_col = col_idx + 1
                if col_idx > max_col:
                    max_col = col_idx

                cell_type = c_el.attrib.get('t', '')
                val = None
                if cell_type == 's':
                    v_el = c_el.find(f'{ns_main}v')
                    if v_el is not None and v_el.text is not None:
                        s_idx = int(v_el.text)
                        val = shared_strings[s_idx] if 0 <= s_idx < len(shared_strings) else ''
                elif cell_type == 'inlineStr':
                    is_el = c_el.find(f'{ns_main}is')
                    if is_el is not None:
                        val = ''.join(t.text or '' for t in is_el.iter(f'{ns_main}t'))
                else:
                    v_el = c_el.find(f'{ns_main}v')
                    if v_el is not None:
                        val = v_el.text

                row_cells[col_idx] = val

            if max_col >= 0:
                rows.append([row_cells.get(i) for i in range(max_col + 1)])

        return rows


class EcomProductImageImportWizard(models.TransientModel):
    _name = 'ecom.product.image.import.wizard'
    _description = 'Bulk Import Variant Images from Excel/CSV by Barcode'

    file_data = fields.Binary(string="Excel (.xlsx) or CSV File", required=True)
    file_name = fields.Char(string="Filename")
    barcode_column = fields.Char(
        string="Barcode Column Header",
        default="barcode",
        required=True,
        help="Column name in your spreadsheet containing the product variant barcode (case-insensitive).",
    )
    image_url_column = fields.Char(
        string="Main Image URL Column Header",
        default="image_url",
        required=True,
        help="Column name containing the main image URL (case-insensitive).",
    )
    extra_urls_column = fields.Char(
        string="Extra Gallery URLs Column (Optional)",
        default="extra_image_urls",
        help="Optional column name containing comma or newline separated extra gallery image URLs.",
    )
    overwrite_existing = fields.Boolean(
        string="Overwrite Existing Main Image",
        default=False,
        help="If unchecked, variants that already have a main image will not be overwritten.",
    )
    import_mode = fields.Selection(
        [
            ('queue', 'Queue for Background Download (Recommended for 30+ products)'),
            ('immediate', 'Download Immediately (Best for small batches < 30)'),
        ],
        string="Processing Mode",
        default='queue',
        required=True,
    )
    state = fields.Selection(
        [('upload', 'Upload'), ('done', 'Done')],
        default='upload',
    )
    result_summary = fields.Text(string="Import Summary", readonly=True)

    @staticmethod
    def _normalize_barcode(value):
        """Clean barcode strings and fix Excel numeric float/scientific formatting."""
        if value is None:
            return ''
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        text = str(value).strip()
        if text.endswith('.0') and text[:-2].isdigit():
            return text[:-2]
        # Handle scientific notation from Excel XML (e.g. '6.22103E+12')
        if re.match(r'^\d+(\.\d+)?[eE]\+?\d+$', text):
            try:
                fval = float(text)
                if fval.is_integer():
                    return str(int(fval))
            except ValueError:
                pass
        return text

    def _read_rows(self):
        """Parse uploaded .xlsx or .csv file into a list of dicts keyed by lowercase header name."""
        if not self.file_data:
            raise UserError(_("Please upload an Excel (.xlsx) or CSV file."))

        raw_bytes = base64.b64decode(self.file_data)
        filename = (self.file_name or '').lower()

        if filename.endswith('.xlsx') or raw_bytes[:2] == b'PK':
            if openpyxl:
                wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
                ws = wb.active
                raw_rows = list(ws.iter_rows(values_only=True))
            else:
                try:
                    raw_rows = _read_xlsx_stdlib(raw_bytes)
                except zipfile.BadZipFile:
                    raise UserError(_("The uploaded file is not a valid .xlsx Excel workbook."))

            if not raw_rows:
                raise UserError(_("The uploaded Excel file is empty."))

            raw_headers = raw_rows[0]
            headers = [str(h).strip().lower() if h is not None else '' for h in raw_headers]
            rows = []
            for values in raw_rows[1:]:
                if not any(v is not None and str(v).strip() for v in values):
                    continue
                row_dict = {
                    headers[i]: values[i] if i < len(values) else None
                    for i in range(len(headers))
                    if headers[i]
                }
                rows.append(row_dict)
            return headers, rows

        # Default: CSV parsing (handles UTF-8 with BOM or Latin-1 fallback)
        try:
            text = raw_bytes.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw_bytes.decode('latin-1')

        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise UserError(_("The uploaded CSV file has no header row."))

        headers = [str(h).strip().lower() for h in reader.fieldnames if h]
        rows = []
        for raw_row in reader:
            row_dict = {
                str(k).strip().lower(): v
                for k, v in raw_row.items()
                if k is not None
            }
            if any(v is not None and str(v).strip() for v in row_dict.values()):
                rows.append(row_dict)
        return headers, rows

    def action_import_images(self):
        self.ensure_one()
        headers, rows = self._read_rows()

        bc_col = (self.barcode_column or '').strip().lower()
        img_col = (self.image_url_column or '').strip().lower()
        extra_col = (self.extra_urls_column or '').strip().lower()

        if bc_col not in headers:
            raise UserError(
                _("Column '%s' was not found. Available columns: %s")
                % (self.barcode_column, ', '.join(headers))
            )
        if img_col not in headers and (not extra_col or extra_col not in headers):
            raise UserError(
                _("Column '%s' was not found. Available columns: %s")
                % (self.image_url_column, ', '.join(headers))
            )

        # Pre-fetch all matching variants in a single DB query for speed
        row_entries = []
        all_barcodes = set()
        for row in rows:
            barcode = self._normalize_barcode(row.get(bc_col))
            main_url = str(row.get(img_col) or '').strip() if img_col in row else ''
            extra_urls = str(row.get(extra_col) or '').strip() if extra_col and extra_col in row else ''
            if not barcode:
                continue
            if not main_url and not extra_urls:
                continue
            all_barcodes.add(barcode)
            row_entries.append((barcode, main_url, extra_urls))

        Product = self.env['product.product']
        variants = Product.search([('barcode', 'in', list(all_barcodes))])
        variant_by_barcode = {v.barcode: v for v in variants if v.barcode}

        matched_variants = Product.browse()
        skipped_existing = 0
        not_found_barcodes = []

        for barcode, main_url, extra_urls in row_entries:
            variant = variant_by_barcode.get(barcode)
            if not variant:
                not_found_barcodes.append(barcode)
                continue

            if not self.overwrite_existing and variant.image_1920 and not extra_urls:
                skipped_existing += 1
                continue

            write_vals = {
                'image_import_overwrite': self.overwrite_existing,
                'image_import_status': 'pending',
                'image_import_error': False,
            }
            if main_url:
                write_vals['image_url'] = main_url
            if extra_urls:
                write_vals['extra_image_urls'] = extra_urls

            variant.with_context(skip_image_url_queue=True).write(write_vals)
            matched_variants |= variant

        downloaded_ok = 0
        download_errors = []

        if self.import_mode == 'immediate':
            for variant in matched_variants:
                ok, errs = variant._process_single_variant_image_urls(overwrite=self.overwrite_existing)
                if ok:
                    downloaded_ok += 1
                else:
                    download_errors.append(f"{variant.barcode}: {'; '.join(errs)}")

        lines = [
            f"Total valid rows read: {len(row_entries)}",
            f"Matched variants: {len(matched_variants)}",
            f"Skipped (already has main image): {skipped_existing}",
            f"Barcodes not found in Odoo: {len(not_found_barcodes)}",
        ]

        if self.import_mode == 'queue':
            lines.append(
                "\nStatus: Queued for background download. "
                "The scheduled job will download and compress images automatically in batches of 30 every 5 minutes."
            )
        else:
            lines.append(f"Downloaded successfully: {downloaded_ok}")
            lines.append(f"Download errors: {len(download_errors)}")

        if not_found_barcodes:
            preview = ', '.join(not_found_barcodes[:30])
            suffix = f" ... (+{len(not_found_barcodes) - 30} more)" if len(not_found_barcodes) > 30 else ""
            lines.append(f"\nMissing Barcodes:\n{preview}{suffix}")

        if download_errors:
            preview_errs = '\n'.join(download_errors[:20])
            suffix = f"\n... (+{len(download_errors) - 20} more)" if len(download_errors) > 20 else ""
            lines.append(f"\nDownload Errors:\n{preview_errs}{suffix}")

        self.write({
            'state': 'done',
            'result_summary': '\n'.join(lines),
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
