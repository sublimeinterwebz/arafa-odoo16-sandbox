import base64
import datetime
import html as html_lib
import io
import math
import re
import textwrap

from reportlab.graphics.barcode import code128
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from odoo import fields, http
from odoo.http import request

from .vector_barcode import (
    DOT_PT,
    _get_fonts,
    _has_arabic,
    _shape_for_reportlab,
    _snap_dot,
)

try:
    from PIL import Image
except ImportError:
    Image = None


# ---------------------------------------------------------------------------
# Helpers: HTML footer stripping & 1-bit Monochrome Logo Conversion
# ---------------------------------------------------------------------------
def _html_to_lines(raw_html):
    if not raw_html:
        return []
    txt = str(raw_html)
    txt = re.sub(r"(?i)<br\s*/?>", "\n", txt)
    txt = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", txt)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = html_lib.unescape(txt)
    lines = []
    for ln in txt.splitlines():
        clean = " ".join(ln.split())
        if clean:
            lines.append(clean)
    return lines


def _prepare_mono_logo(logo_b64, max_w_pt, max_h_pt):
    """Convert Odoo res_company.logo into a crisp 1-bit monochrome PNG at 203 DPI."""
    if not logo_b64 or not Image:
        return None
    try:
        raw = base64.b64decode(logo_b64)
        img = Image.open(io.BytesIO(raw))
        # Flatten alpha onto pure white
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(bg, rgba).convert("RGB")
        else:
            img = img.convert("RGB")

        # Target 203-DPI pixel box
        max_w_px = max(16, int(round(max_w_pt / DOT_PT)))
        max_h_px = max(16, int(round(max_h_pt / DOT_PT)))
        w_px, h_px = img.size
        scale = min(max_w_px / float(w_px), max_h_px / float(h_px))
        new_w = max(1, int(round(w_px * scale)))
        new_h = max(1, int(round(h_px * scale)))

        resample = getattr(Image, "Resampling", Image).LANCZOS
        resized = img.resize((new_w, new_h), resample).convert("L")
        # Pure 1-bit threshold (zero dithering -> solid black thermal burn)
        mono = resized.point(lambda p: 0 if p < 185 else 255, "1")

        out = io.BytesIO()
        mono.save(out, format="PNG")
        out.seek(0)
        return ImageReader(out), new_w * DOT_PT, new_h * DOT_PT
    except Exception:
        return None


def _wrap_text_to_width(pdf_canvas, text, font_name, font_size, max_w_pt):
    raw = " ".join((text or "").split())
    if not raw:
        return []
    words = raw.split(" ")
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        vis = _shape_for_reportlab(candidate)
        if pdf_canvas.stringWidth(vis, font_name, font_size) <= max_w_pt:
            current = candidate
        else:
            if current:
                lines.append(current)
            # If single word still exceeds max_w_pt, split by characters
            if pdf_canvas.stringWidth(_shape_for_reportlab(word), font_name, font_size) > max_w_pt:
                chunk = ""
                for ch in word:
                    cand_ch = chunk + ch
                    if pdf_canvas.stringWidth(_shape_for_reportlab(cand_ch), font_name, font_size) <= max_w_pt:
                        chunk = cand_ch
                    else:
                        if chunk:
                            lines.append(chunk)
                        chunk = ch
                current = chunk
            else:
                current = word
    if current:
        lines.append(current)
    return lines


def _format_num(val):
    try:
        return "{:,.2f}".format(float(val or 0.0))
    except Exception:
        return "0.00"


def _format_qty(val):
    try:
        return "%g" % float(val or 0.0)
    except Exception:
        return "0"


def _format_dt_ar(dt_val, env):
    if not dt_val:
        return ""
    local_dt = fields.Datetime.context_timestamp(env.user, dt_val)
    return local_dt.strftime("%d-%m-%Y %I:%M %p").replace("AM", "ص").replace("PM", "م")


def _format_dt_en(dt_val, env):
    if not dt_val:
        return ""
    local_dt = fields.Datetime.context_timestamp(env.user, dt_val)
    return local_dt.strftime("%d-%m-%Y %I:%M %p")


# ---------------------------------------------------------------------------
# Two-Pass Dynamic-Height Vector Thermal Receipt Builder (203 DPI)
# ---------------------------------------------------------------------------
class ThermalReceiptRenderer:
    """
    Renders crisp 203-DPI vector thermal receipts with exact auto-calculated page
    height (eliminating fixed 600mm blank tails and browser fit-to-page shrinking).
    """

    def __init__(self, width_mm=72.0, rtl=True):
        self.w_mm = float(width_mm)
        self.w = self.w_mm * mm
        self.is_narrow = (self.w_mm < 62.0)
        self.rtl = bool(rtl)
        self.margin_x = (1.8 * mm) if self.is_narrow else (2.2 * mm)
        self.margin_top = 3.0 * mm
        self.margin_bottom = 4.5 * mm
        self.content_w = self.w - 2.0 * self.margin_x
        self.x_left = self.margin_x
        self.x_right = self.w - self.margin_x
        self.font_bold, self.font_reg = _get_fonts()
        self.scale = 0.84 if self.is_narrow else 1.0

    def _fs(self, base_pt):
        return round(base_pt * self.scale, 2)

    def _build_barcode(self, value, max_w_pt, bar_h_pt):
        code = (value or "").strip()
        if not code:
            return None
        quiet_pt = 2.0 * mm
        avail_w = max(24.0, max_w_pt - 2.0 * quiet_pt)
        bar_h = _snap_dot(bar_h_pt)
        for ndots in (4, 3, 2, 1):
            bc = code128.Code128(code, barWidth=ndots * DOT_PT, barHeight=bar_h, quiet=False)
            if bc.width <= avail_w:
                return bc
        probe = code128.Code128(code, barWidth=DOT_PT, barHeight=bar_h, quiet=False)
        scale = avail_w / max(probe.width, 1.0)
        return code128.Code128(code, barWidth=DOT_PT * scale, barHeight=bar_h, quiet=False)

    def render_receipt(self, pdf_canvas, data):
        """
        Two-pass render:
        Pass 1 measures exact content height on a scratch canvas.
        Pass 2 sets exact (width, height) page size and draws pure #000000 vectors.
        """
        scratch = canvas.Canvas(io.BytesIO(), pagesize=(self.w, 1000 * mm))
        total_h = self._draw_or_measure(scratch, data, total_h=1000 * mm, dry_run=True)
        final_h = max(35.0 * mm, math.ceil(total_h / mm) * mm)

        pdf_canvas.setPageSize((self.w, final_h))
        pdf_canvas.setFillColorRGB(0, 0, 0)
        pdf_canvas.setStrokeColorRGB(0, 0, 0)
        self._draw_or_measure(pdf_canvas, data, total_h=final_h, dry_run=False)
        pdf_canvas.showPage()

    def render_barcode_slip(self, pdf_canvas, company_name, doc_name):
        """Compact tear-off barcode slip (2nd page of Summaries Thermal Receipt Ar PT)."""
        slip_data = {
            "slip_only": True,
            "company_name": company_name,
            "doc_name": doc_name,
        }
        scratch = canvas.Canvas(io.BytesIO(), pagesize=(self.w, 200 * mm))
        total_h = self._draw_slip_or_measure(scratch, slip_data, total_h=200 * mm, dry_run=True)
        final_h = max(38.0 * mm, math.ceil(total_h / mm) * mm)

        pdf_canvas.setPageSize((self.w, final_h))
        pdf_canvas.setFillColorRGB(0, 0, 0)
        pdf_canvas.setStrokeColorRGB(0, 0, 0)
        self._draw_slip_or_measure(pdf_canvas, slip_data, total_h=final_h, dry_run=False)
        pdf_canvas.showPage()

    def _draw_slip_or_measure(self, c, data, total_h, dry_run):
        y = self.margin_top + 2.0 * mm

        def draw_center(text, fs, bold=True, gap_after=2.5 * mm):
            nonlocal y
            if not text:
                return
            fn = self.font_bold if bold else self.font_reg
            lines = _wrap_text_to_width(c, text, fn, fs, self.content_w)
            lh = fs * 1.25
            for ln in lines:
                if not dry_run:
                    c.setFont(fn, fs)
                    c.setFillColorRGB(0, 0, 0)
                    c.drawCentredString(self.w / 2.0, total_h - (y + fs * 0.85), _shape_for_reportlab(ln))
                y += lh
            y += gap_after

        draw_center(data.get("company_name"), self._fs(14.0), bold=True, gap_after=2.5 * mm)
        draw_center(data.get("doc_name"), self._fs(11.0), bold=True, gap_after=3.0 * mm)

        bc_h = 16.0 * mm
        bc = self._build_barcode(data.get("doc_name"), self.content_w, bc_h)
        if bc:
            if not dry_run:
                bx = _snap_dot((self.w - bc.width) / 2.0)
                by = _snap_dot(total_h - (y + bc.height))
                c.setFillColorRGB(0, 0, 0)
                bc.drawOn(c, bx, by)
            y += bc.height + 2.0 * mm

        return y + self.margin_bottom

    def _draw_or_measure(self, c, data, total_h, dry_run):
        y = self.margin_top
        cx = self.w / 2.0

        def hline(stroke_dots=2, dashed=False, pad_top=1.5 * mm, pad_bot=1.8 * mm):
            nonlocal y
            y += pad_top
            if not dry_run:
                ly = _snap_dot(total_h - y)
                c.saveState()
                c.setStrokeColorRGB(0, 0, 0)
                c.setLineWidth(stroke_dots * DOT_PT)
                if dashed:
                    c.setDash(3.0, 2.0)
                c.line(_snap_dot(self.x_left), ly, _snap_dot(self.x_right), ly)
                c.restoreState()
            y += pad_bot

        def draw_centered_lines(text, fs, bold=True, gap_after=1.6 * mm):
            nonlocal y
            if not text:
                return
            fn = self.font_bold if bold else self.font_reg
            lines = _wrap_text_to_width(c, text, fn, fs, self.content_w)
            lh = fs * 1.26
            for ln in lines:
                if not dry_run:
                    c.setFont(fn, fs)
                    c.setFillColorRGB(0, 0, 0)
                    c.drawCentredString(cx, total_h - (y + fs * 0.85), _shape_for_reportlab(ln))
                y += lh
            y += gap_after

        def draw_meta_line(label, value, fs, bold=True, gap_after=1.4 * mm):
            nonlocal y
            if not value:
                return
            full_text = f"{label}: {value}" if label else str(value)
            fn = self.font_bold if bold else self.font_reg
            lines = _wrap_text_to_width(c, full_text, fn, fs, self.content_w)
            lh = fs * 1.26
            for ln in lines:
                if not dry_run:
                    c.setFont(fn, fs)
                    c.setFillColorRGB(0, 0, 0)
                    vis = _shape_for_reportlab(ln)
                    if self.rtl:
                        c.drawRightString(self.x_right, total_h - (y + fs * 0.85), vis)
                    else:
                        c.drawString(self.x_left, total_h - (y + fs * 0.85), vis)
                y += lh
            y += gap_after

        # --- 1. Company Logo (1-bit thresholded) ---
        logo_info = data.get("logo_info")
        if logo_info:
            img_reader, lw_pt, lh_pt = logo_info
            if not dry_run:
                lx = _snap_dot((self.w - lw_pt) / 2.0)
                ly = _snap_dot(total_h - (y + lh_pt))
                c.drawImage(img_reader, lx, ly, width=lw_pt, height=lh_pt, mask=None)
            y += lh_pt + 2.0 * mm

        # --- 2. Company Name, Phone, Invoice Number ---
        draw_centered_lines(data.get("company_name"), self._fs(13.5), bold=True, gap_after=1.6 * mm)
        if data.get("phones"):
            draw_centered_lines(data["phones"], self._fs(8.8), bold=True, gap_after=1.8 * mm)
        draw_centered_lines(data.get("doc_name"), self._fs(10.5), bold=True, gap_after=1.5 * mm)

        # --- 3. Vector Code 128 Invoice Barcode ---
        bc_h = 12.0 * mm if not self.is_narrow else 10.0 * mm
        bc = self._build_barcode(data.get("doc_name"), self.content_w, bc_h)
        if bc:
            if not dry_run:
                bx = _snap_dot((self.w - bc.width) / 2.0)
                by = _snap_dot(total_h - (y + bc.height))
                c.setFillColorRGB(0, 0, 0)
                bc.drawOn(c, bx, by)
            y += bc.height + 2.0 * mm

        # --- 4. Date, Customer, Employee ---
        if data.get("date_line"):
            draw_centered_lines(data["date_line"], self._fs(8.5), bold=True, gap_after=1.6 * mm)
        if data.get("customer_name"):
            lbl = "العميل" if self.rtl else "Customer"
            draw_meta_line(lbl, data["customer_name"], self._fs(9.5), bold=True, gap_after=1.2 * mm)
        if data.get("employee_name"):
            lbl = "الموظف" if self.rtl else "Employee"
            draw_meta_line(lbl, data["employee_name"], self._fs(9.5), bold=True, gap_after=1.2 * mm)

        hline(stroke_dots=2, dashed=True, pad_top=1.2 * mm, pad_bot=1.8 * mm)

        # --- 5. Line Items Table ---
        # Column proportions:
        # RTL (left->right on page): [Total 24%] [Qty 16%] [Col2 (Disc/Price) 16%] [Item 44%]
        # LTR (left->right on page): [Item 44%] [Col2 16%] [Qty 16%] [Total 24%]
        w_item = self.content_w * 0.44
        w_col2 = self.content_w * 0.16
        w_qty = self.content_w * 0.16
        w_tot = self.content_w * 0.24

        if self.rtl:
            x_tot_l, x_tot_r = self.x_left, self.x_left + w_tot
            x_qty_l, x_qty_r = x_tot_r, x_tot_r + w_qty
            x_c2_l, x_c2_r = x_qty_r, x_qty_r + w_col2
            x_it_l, x_it_r = x_c2_r, self.x_right
        else:
            x_it_l, x_it_r = self.x_left, self.x_left + w_item
            x_c2_l, x_c2_r = x_it_r, x_it_r + w_col2
            x_qty_l, x_qty_r = x_c2_r, x_c2_r + w_qty
            x_tot_l, x_tot_r = x_qty_r, self.x_right

        headers = data.get("headers", ("الصنف", "خصم", "كمية", "اجمالي"))
        h_fs = self._fs(8.8)
        if not dry_run:
            c.setFont(self.font_bold, h_fs)
            c.setFillColorRGB(0, 0, 0)
            hy = total_h - (y + h_fs * 0.9)
            if self.rtl:
                c.drawRightString(x_it_r, hy, _shape_for_reportlab(headers[0]))
            else:
                c.drawString(x_it_l, hy, _shape_for_reportlab(headers[0]))
            c.drawCentredString((x_c2_l + x_c2_r) / 2.0, hy, _shape_for_reportlab(headers[1]))
            c.drawCentredString((x_qty_l + x_qty_r) / 2.0, hy, _shape_for_reportlab(headers[2]))
            if self.rtl:
                c.drawCentredString((x_tot_l + x_tot_r) / 2.0, hy, _shape_for_reportlab(headers[3]))
            else:
                c.drawRightString(x_tot_r, hy, _shape_for_reportlab(headers[3]))
        y += h_fs * 1.35
        hline(stroke_dots=2, dashed=False, pad_top=0.4 * mm, pad_bot=1.4 * mm)

        item_fs = self._fs(8.6)
        attr_fs = self._fs(7.4)
        num_fs = self._fs(8.2)
        item_lh = item_fs * 1.24
        attr_lh = attr_fs * 1.22

        rows = data.get("rows", [])
        for r_idx, row in enumerate(rows):
            name_lines = _wrap_text_to_width(c, row.get("name", ""), self.font_bold, item_fs, w_item - 1.5 * mm)
            attr_lines = _wrap_text_to_width(c, row.get("attrs", ""), self.font_reg, attr_fs, w_item - 1.5 * mm)
            row_text_h = len(name_lines) * item_lh + len(attr_lines) * attr_lh
            row_h = max(row_text_h, num_fs * 1.35)

            if not dry_run:
                c.setFillColorRGB(0, 0, 0)
                cur_y = y
                c.setFont(self.font_bold, item_fs)
                for ln in name_lines:
                    vis = _shape_for_reportlab(ln)
                    by = total_h - (cur_y + item_fs * 0.85)
                    if self.rtl:
                        c.drawRightString(x_it_r, by, vis)
                    else:
                        c.drawString(x_it_l, by, vis)
                    cur_y += item_lh

                if attr_lines:
                    c.setFont(self.font_reg, attr_fs)
                    for ln in attr_lines:
                        vis = _shape_for_reportlab(ln)
                        by = total_h - (cur_y + attr_fs * 0.85)
                        if self.rtl:
                            c.drawRightString(x_it_r, by, vis)
                        else:
                            c.drawString(x_it_l, by, vis)
                        cur_y += attr_lh

                # Numeric columns (auto-shrink slightly if long number)
                num_y = total_h - (y + num_fs * 0.88)
                for val_str, xl, xr, align_mode in (
                    (row.get("col2", ""), x_c2_l, x_c2_r, "center"),
                    (row.get("qty", ""), x_qty_l, x_qty_r, "center"),
                    (row.get("total", ""), x_tot_l, x_tot_r, "center" if self.rtl else "right"),
                ):
                    if not val_str:
                        continue
                    fs_try = num_fs
                    avail = (xr - xl) - 1.0
                    while fs_try > 5.8 and c.stringWidth(val_str, self.font_bold, fs_try) > avail:
                        fs_try -= 0.3
                    c.setFont(self.font_bold, fs_try)
                    if align_mode == "right":
                        c.drawRightString(xr, num_y, val_str)
                    else:
                        c.drawCentredString((xl + xr) / 2.0, num_y, val_str)

            y += row_h + 1.0 * mm
            if r_idx < len(rows) - 1:
                hline(stroke_dots=1, dashed=False, pad_top=0.3 * mm, pad_bot=1.1 * mm)

        hline(stroke_dots=2, dashed=False, pad_top=1.2 * mm, pad_bot=1.8 * mm)

        # --- 6. Totals Block ---
        for t_label, t_val, is_bold in data.get("totals", []):
            t_fs = self._fs(10.5 if is_bold else 9.6)
            fn = self.font_bold if is_bold else self.font_reg
            if not dry_run:
                c.setFont(fn, t_fs)
                c.setFillColorRGB(0, 0, 0)
                ty = total_h - (y + t_fs * 0.88)
                vis_lbl = _shape_for_reportlab(t_label)
                if self.rtl:
                    c.drawRightString(self.x_right, ty, vis_lbl)
                    c.drawString(self.x_left + 1.0 * mm, ty, str(t_val))
                else:
                    c.drawString(self.x_left, ty, vis_lbl)
                    c.drawRightString(self.x_right, ty, str(t_val))
            y += t_fs * 1.48

        y += 2.2 * mm

        # --- 7. Paid Stamp ("خالص الثمن" / boxed "FULLY PAID") ---
        paid_stamp = data.get("paid_stamp")
        if paid_stamp:
            s_fs = self._fs(13.0 if self.rtl else 11.5)
            box_h = s_fs * 1.75
            if not dry_run:
                c.setFont(self.font_bold, s_fs)
                c.setFillColorRGB(0, 0, 0)
                if data.get("paid_stamp_box"):
                    c.setLineWidth(2 * DOT_PT)
                    c.setStrokeColorRGB(0, 0, 0)
                    c.rect(
                        _snap_dot(self.x_left + 4.0 * mm),
                        _snap_dot(total_h - (y + box_h)),
                        _snap_dot(self.content_w - 8.0 * mm),
                        _snap_dot(box_h),
                        stroke=1,
                        fill=0,
                    )
                c.drawCentredString(cx, total_h - (y + box_h * 0.68), _shape_for_reportlab(paid_stamp))
            y += box_h + 2.0 * mm

        # --- 8. Company Report Footer ---
        for f_line in data.get("footer_lines", []):
            draw_centered_lines(f_line, self._fs(8.0), bold=True, gap_after=0.9 * mm)

        # --- 9. Printed Timestamp ---
        if data.get("printed_line"):
            y += 1.0 * mm
            draw_centered_lines(data["printed_line"], self._fs(7.4), bold=False, gap_after=0.5 * mm)

        return y + self.margin_bottom


# ---------------------------------------------------------------------------
# Data Extraction for All 6 Thermal Receipt Reports in receipt_report.xml
# ---------------------------------------------------------------------------
def _company_phones(company):
    parts = [p for p in [company.phone, getattr(company, "mobile", None)] if p]
    return " - ".join(parts)


def _line_attrs(product):
    if not product:
        return ""
    vals = getattr(product, "product_template_attribute_value_ids", False)
    if vals:
        return ", ".join(vals.mapped("name"))
    return ""


def _build_common_header(company, renderer, doc_name, date_line, printed_line,
                         customer_name=None, employee_name=None):
    logo_max_w = renderer.content_w * 0.78
    logo_max_h = 22.0 * mm if not renderer.is_narrow else 16.0 * mm
    logo_info = _prepare_mono_logo(company.logo, logo_max_w, logo_max_h) if company.logo else None
    return {
        "logo_info": logo_info,
        "company_name": company.name or "",
        "phones": _company_phones(company),
        "doc_name": doc_name or "",
        "date_line": date_line,
        "customer_name": customer_name,
        "employee_name": employee_name,
        "footer_lines": _html_to_lines(company.report_footer),
        "printed_line": f"Printed: {printed_line}",
    }


def _invoice_totals_ar(doc, include_partner_balance=False):
    totals = []
    amt_before = float(getattr(doc, "amount_before_discount", doc.amount_total) or 0.0)
    disc_total = float(getattr(doc, "discount_total", 0.0) or 0.0)
    amt_total = float(doc.amount_total or 0.0)
    amt_res = float(doc.amount_residual or 0.0)
    paid = amt_total - amt_res

    if abs(amt_before - amt_total) > 0.005:
        totals.append(("الاجمالي", _format_num(amt_before), False))
    if disc_total > 0.005:
        totals.append(("الخصم", _format_num(disc_total), False))
    totals.append(("الاجمالي الصافي", _format_num(amt_total), True))
    if paid > 0.005:
        totals.append(("المدفوع", _format_num(paid), True))
    if amt_res > 0.005:
        totals.append(("المتبقي", _format_num(amt_res), True))

    if include_partner_balance:
        ledger_bal = float(getattr(doc, "partner_ledger_balance", 0.0) or 0.0)
        if ledger_bal > 0.005:
            totals.append(("رصيد العميل", _format_num(ledger_bal + amt_res), True))
    return totals


def _invoice_totals_en(doc):
    totals = []
    amt_before = float(getattr(doc, "amount_before_discount", doc.amount_total) or 0.0)
    disc_total = float(getattr(doc, "discount_total", 0.0) or 0.0)
    amt_total = float(doc.amount_total or 0.0)
    amt_res = float(doc.amount_residual or 0.0)
    paid = amt_total - amt_res

    if abs(amt_before - amt_total) > 0.005:
        totals.append(("Total", _format_num(amt_before), False))
    if disc_total > 0.005:
        totals.append(("Discount", _format_num(disc_total), False))
    totals.append(("Net Total", _format_num(amt_total), True))
    if paid > 0.005:
        totals.append(("Paid", _format_num(paid), True))
    if amt_res > 0.005:
        totals.append(("Due", _format_num(amt_res), True))
    return totals


class VectorReceiptController(http.Controller):

    @http.route("/acc_enhance/vector_receipt_pdf", type="http", auth="user", methods=["GET"])
    def generate_vector_receipt_pdf(self, report_name="", ids="", receipt_width="72", disposition="inline", **kw):
        env = request.env
        company = env.company
        try:
            width_mm = max(40.0, min(120.0, float(receipt_width or 72.0)))
        except (TypeError, ValueError):
            width_mm = 72.0
        disp = "attachment" if disposition == "attachment" else "inline"

        doc_ids = []
        if ids:
            for part in str(ids).split(","):
                part = part.strip()
                if part.isdigit():
                    doc_ids.append(int(part))

        now_dt = datetime.datetime.now()
        printed_str = _format_dt_en(now_dt, env)

        buf = io.BytesIO()
        pdf = canvas.Canvas(buf, pagesize=(width_mm * mm, 120 * mm))
        pdf.setTitle(f"Thermal Receipt ({int(width_mm)}mm - 203 DPI Vector)")

        page_count = 0

        # --- Built-in Test Receipt (Arabic + Vector Barcode + 1-bit Logo) ---
        if report_name == "acc_enhance.vector_receipt_test":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            data = _build_common_header(
                company, renderer,
                doc_name="INV/2026/000848",
                date_line=f"التاريخ {_format_dt_ar(now_dt, env)}",
                printed_line=printed_str,
                customer_name="عميل نقدي",
                employee_name=env.user.name,
            )
            data["headers"] = ("الصنف", "خصم", "كمية", "اجمالي")
            data["rows"] = [
                {
                    "name": "سجاد كهرمان",
                    "attrs": "3 x 4, كافيه",
                    "col2": "20%",
                    "qty": "1",
                    "total": "3,504.89",
                },
                {
                    "name": "طقم لحاف قطن مقلم 3 قطع",
                    "attrs": "كبير, بيج",
                    "col2": "",
                    "qty": "2",
                    "total": "2,400.00",
                },
            ]
            data["totals"] = [
                ("الاجمالي", "6,781.11", False),
                ("الخصم", "876.22", False),
                ("الاجمالي الصافي", "5,904.89", True),
                ("المدفوع", "5,904.89", True),
            ]
            data["paid_stamp"] = "خالص الثمن"
            data["paid_stamp_box"] = False
            renderer.render_receipt(pdf, data)
            page_count += 1

        # --- 1. Thermal Receipt Ar (account.move) ---
        elif report_name == "acc_enhance.report_receipt_fresh_ar":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                emp = getattr(doc, "employee_id", False)
                data = _build_common_header(
                    comp, renderer,
                    doc_name=doc.name,
                    date_line=f"التاريخ {_format_dt_ar(doc.create_date, env)}",
                    printed_line=printed_str,
                    customer_name=doc.partner_id.name if doc.partner_id else "",
                    employee_name=emp.name if emp else "",
                )
                data["headers"] = ("الصنف", "خصم", "كمية", "اجمالي")
                rows = []
                for line in doc.invoice_line_ids:
                    if getattr(line, "display_type", False) and line.display_type != "product":
                        continue
                    rows.append({
                        "name": line.product_id.name if line.product_id else (line.name or ""),
                        "attrs": _line_attrs(line.product_id),
                        "col2": f"{int(round(line.discount))}%" if (line.discount or 0.0) > 0 else "",
                        "qty": _format_qty(line.quantity),
                        "total": _format_num(line.price_subtotal),
                    })
                data["rows"] = rows
                data["totals"] = _invoice_totals_ar(doc, include_partner_balance=False)
                if abs(float(doc.amount_residual or 0.0)) < 0.005:
                    data["paid_stamp"] = "خالص الثمن"
                renderer.render_receipt(pdf, data)
                page_count += 1

        # --- 2. Summaries Thermal Receipt Ar (account.move -> grouped_line_ids) ---
        elif report_name == "acc_enhance.report_receipt_wholesale_fresh_ar":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                data = _build_common_header(
                    comp, renderer,
                    doc_name=doc.name,
                    date_line=f"التاريخ {_format_dt_ar(doc.create_date, env)}",
                    printed_line=printed_str,
                )
                data["headers"] = ("الصنف", "سعر", "عدد/كمية", "اجمالي")
                rows = []
                for line in getattr(doc, "grouped_line_ids", []):
                    bprice = float(getattr(line, "bprice", 0.0) or 0.0)
                    pdisc = float(getattr(line, "product_discount", 0.0) or 0.0)
                    net_p = bprice * (1.0 - (pdisc / 100.0))
                    cnt = float(getattr(line, "count", 0.0) or 0.0)
                    tq = float(getattr(line, "total_quantity", 0.0) or 0.0)
                    qty_str = _format_qty(tq) if abs(cnt - tq) < 1e-6 else f"{_format_qty(cnt)} / {_format_qty(tq)}"
                    rows.append({
                        "name": line.product_id.name if line.product_id else "",
                        "attrs": _line_attrs(line.product_id),
                        "col2": _format_qty(round(net_p, 2)),
                        "qty": qty_str,
                        "total": _format_num(line.price_subtotal),
                    })
                data["rows"] = rows
                data["totals"] = _invoice_totals_ar(doc, include_partner_balance=False)
                if abs(float(doc.amount_residual or 0.0)) < 0.005:
                    data["paid_stamp"] = "خالص الثمن"
                renderer.render_receipt(pdf, data)
                page_count += 1

        # --- 3. Summaries Thermal Receipt Ar PT (account.move -> grouped_line_ids_pt + Tear-off Slip) ---
        elif report_name == "acc_enhance.report_receipt_wholesale_fresh_ar_pt":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                emp = getattr(doc, "employee_id", False)
                data = _build_common_header(
                    comp, renderer,
                    doc_name=doc.name,
                    date_line=f"التاريخ {_format_dt_ar(doc.create_date, env)}",
                    printed_line=printed_str,
                    customer_name=doc.partner_id.name if doc.partner_id else "",
                    employee_name=emp.name if emp else "",
                )
                data["headers"] = ("الصنف", "سعر", "عدد/كمية", "اجمالي")
                rows = []
                for line in getattr(doc, "grouped_line_ids_pt", []):
                    bprice = float(getattr(line, "bprice", 0.0) or 0.0)
                    pdisc = float(getattr(line, "product_discount", 0.0) or 0.0)
                    net_p = bprice * (1.0 - (pdisc / 100.0))
                    cnt = float(getattr(line, "count", 0.0) or 0.0)
                    tq = float(getattr(line, "total_quantity", 0.0) or 0.0)
                    qty_str = _format_qty(tq) if abs(cnt - tq) < 1e-6 else f"{_format_qty(cnt)} / {_format_qty(tq)}"
                    rows.append({
                        "name": line.product_template_id.name if getattr(line, "product_template_id", False) else "",
                        "attrs": "",
                        "col2": _format_qty(round(net_p, 2)),
                        "qty": qty_str,
                        "total": _format_num(line.price_subtotal),
                    })
                data["rows"] = rows
                data["totals"] = _invoice_totals_ar(doc, include_partner_balance=True)
                if abs(float(doc.amount_residual or 0.0)) < 0.005:
                    data["paid_stamp"] = "خالص الثمن"
                renderer.render_receipt(pdf, data)
                page_count += 1
                # Separate compact tear-off barcode page matching receipt_report.xml
                renderer.render_barcode_slip(pdf, comp.name or "", doc.name or "")
                page_count += 1

        # --- 4. Thermal Receipt CN Ar (account.move + posted out_refund credit notes) ---
        elif report_name == "acc_enhance.report_receipt_fresh_ar_cn":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                credit_notes = env["account.move"].search([
                    ("move_type", "=", "out_refund"),
                    ("invoice_origin", "=", doc.name),
                    ("state", "=", "posted"),
                ])
                data = _build_common_header(
                    comp, renderer,
                    doc_name=doc.name,
                    date_line=f"التاريخ {_format_dt_ar(doc.create_date, env)}",
                    printed_line=printed_str,
                )
                data["headers"] = ("الصنف", "خصم", "كمية", "اجمالي")
                rows = []
                net_gross = 0.0
                net_total_final = 0.0

                for line in doc.invoice_line_ids:
                    if getattr(line, "display_type", False) and line.display_type != "product":
                        continue
                    tq = float(getattr(line, "tq", line.quantity) or 0.0)
                    net_gross += float(line.price_unit or 0.0) * tq
                    net_total_final += float(line.price_subtotal or 0.0)
                    rows.append({
                        "name": line.product_id.name if line.product_id else (line.name or ""),
                        "attrs": _line_attrs(line.product_id),
                        "col2": f"{int(round(line.discount))}%" if (line.discount or 0.0) > 0 else "",
                        "qty": _format_qty(line.quantity),
                        "total": _format_num(line.price_subtotal),
                    })

                for rline in credit_notes.mapped("invoice_line_ids"):
                    if getattr(rline, "display_type", False) and rline.display_type != "product":
                        continue
                    tq = float(getattr(rline, "tq", rline.quantity) or 0.0)
                    net_gross -= float(rline.price_unit or 0.0) * tq
                    net_total_final -= float(rline.price_subtotal or 0.0)
                    pname = rline.product_id.name if rline.product_id else (rline.name or "")
                    rows.append({
                        "name": f"مرتجع: {pname}",
                        "attrs": _line_attrs(rline.product_id),
                        "col2": f"{int(round(rline.discount))}%" if (rline.discount or 0.0) > 0 else "",
                        "qty": f"-{_format_qty(rline.quantity)}",
                        "total": f"-{_format_num(rline.price_subtotal)}",
                    })

                net_discount = net_gross - net_total_final
                totals = []
                if net_discount > 0.01:
                    totals.append(("الاجمالي", _format_num(net_gross), False))
                    totals.append(("الخصم", _format_num(net_discount), False))
                totals.append(("الاجمالي الصافي", _format_num(net_total_final), True))

                data["rows"] = rows
                data["totals"] = totals
                renderer.render_receipt(pdf, data)
                page_count += 1

        # --- 5. Thermal Receipt En (account.move, LTR) ---
        elif report_name == "acc_enhance.report_receipt_fresh_en":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=False)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                data = _build_common_header(
                    comp, renderer,
                    doc_name=doc.name,
                    date_line=f"Date: {_format_dt_en(doc.create_date, env)}",
                    printed_line=printed_str,
                )
                data["headers"] = ("Item", "Disc.%", "Qty", "Total")
                rows = []
                for line in doc.invoice_line_ids:
                    if getattr(line, "display_type", False) and line.display_type != "product":
                        continue
                    rows.append({
                        "name": line.product_id.name if line.product_id else (line.name or ""),
                        "attrs": _line_attrs(line.product_id),
                        "col2": f"{int(round(line.discount))}%" if (line.discount or 0.0) > 0 else "",
                        "qty": _format_qty(line.quantity),
                        "total": _format_num(line.price_subtotal),
                    })
                data["rows"] = rows
                data["totals"] = _invoice_totals_en(doc)
                if abs(float(doc.amount_residual or 0.0)) < 0.005:
                    data["paid_stamp"] = "FULLY PAID"
                    data["paid_stamp_box"] = True
                renderer.render_receipt(pdf, data)
                page_count += 1

        # --- 6. Thermal Receipt Ar (sale.order) ---
        elif report_name == "acc_enhance.report_receipt_fresh_sale_ar":
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            for doc in env["sale.order"].browse(doc_ids):
                comp = doc.company_id or company
                dt_src = doc.date_order or doc.create_date
                data = _build_common_header(
                    comp, renderer,
                    doc_name=doc.name,
                    date_line=f"التاريخ {_format_dt_ar(dt_src, env)}",
                    printed_line=printed_str,
                )
                data["headers"] = ("الصنف", "خصم", "كمية", "اجمالي")
                rows = []
                total_before_discount = 0.0
                for line in doc.order_line:
                    if getattr(line, "display_type", False):
                        continue
                    total_before_discount += float(line.price_unit or 0.0) * float(line.product_uom_qty or 0.0)
                    rows.append({
                        "name": line.product_id.name if line.product_id else (line.name or ""),
                        "attrs": _line_attrs(line.product_id),
                        "col2": f"{int(round(line.discount))}%" if (line.discount or 0.0) > 0 else "",
                        "qty": _format_qty(line.product_uom_qty),
                        "total": _format_num(line.price_subtotal),
                    })
                totals = []
                amt_total = float(doc.amount_total or 0.0)
                if abs(total_before_discount - amt_total) > 0.005:
                    totals.append(("الاجمالي", _format_num(total_before_discount), False))
                if (total_before_discount - amt_total) > 0.01:
                    totals.append(("الخصم", _format_num(total_before_discount - amt_total), False))
                totals.append(("الاجمالي الصافي", _format_num(amt_total), True))

                data["rows"] = rows
                data["totals"] = totals
                renderer.render_receipt(pdf, data)
                page_count += 1

        if page_count == 0:
            renderer = ThermalReceiptRenderer(width_mm=width_mm, rtl=True)
            data = _build_common_header(company, renderer, "", "", printed_str)
            data["headers"] = ("الصنف", "خصم", "كمية", "اجمالي")
            data["rows"] = [{"name": "لا توجد بيانات", "attrs": "", "col2": "", "qty": "", "total": ""}]
            data["totals"] = []
            renderer.render_receipt(pdf, data)

        pdf.save()
        pdf_bytes = buf.getvalue()
        buf.close()

        safe_slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", report_name.split(".")[-1] or "receipt")
        filename = f"{safe_slug}_{int(width_mm)}mm.pdf"
        return request.make_response(
            pdf_bytes,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Length", str(len(pdf_bytes))),
                ("Content-Disposition", f'{disp}; filename="{filename}"'),
                ("Cache-Control", "no-store"),
            ],
        )
