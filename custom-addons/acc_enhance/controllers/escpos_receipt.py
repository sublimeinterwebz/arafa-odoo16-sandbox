import base64
import datetime
import html as html_lib
import io
import math
import re

from reportlab.graphics.barcode import code128

from odoo import fields, http
from odoo.http import request

from .zebra_barcode import (
    _draw_pillow_text,
    _find_ttf_font,
    _measure_text,
    _prepare_pillow_text,
)

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None
    ImageDraw = None
    ImageFont = None


# ---------------------------------------------------------------------------
# ESC/POS Constants (POS-80C = 80mm roll -> 72mm printable = 576 dots @ 203 DPI)
# ---------------------------------------------------------------------------
ESC_INIT = b"\x1b\x40"           # ESC @ : Hardware reset
ESC_ALIGN_CENTER = b"\x1b\x61\x01"
ESC_FEED_4 = b"\x1b\x64\x04"     # Feed 4 lines past cutter blade
GS_CUT_PARTIAL = b"\x1d\x56\x42\x00"  # GS V 66 0 : Feed & Auto-cut (POS-80C standard)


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


def _prepare_logo_image(logo_b64, max_w_px, max_h_px):
    """Convert company logo to crisp 1-bit black-on-white grayscale image (0=black, 255=white)."""
    if not logo_b64 or not Image:
        return None
    try:
        raw = base64.b64decode(logo_b64)
        img = Image.open(io.BytesIO(raw))
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(bg, rgba).convert("RGB")
        else:
            img = img.convert("RGB")

        w_px, h_px = img.size
        scale = min(max_w_px / float(w_px), max_h_px / float(h_px))
        new_w = max(16, int(round(w_px * scale)))
        new_h = max(16, int(round(h_px * scale)))
        resample = getattr(Image, "Resampling", Image).LANCZOS
        resized = img.resize((new_w, new_h), resample).convert("L")
        # Threshold to pure 0 (black) or 255 (white), zero dithering
        return resized.point(lambda p: 0 if p < 185 else 255, "L")
    except Exception:
        return None


def _encode_code128_modules(value):
    """Return list of (is_bar_bool, module_count_int) using ReportLab Code128 encoder."""
    code = (value or "").strip()
    if not code:
        return [], 0
    bc = code128.Code128(code, barWidth=1, barHeight=40, quiet=False)
    bc.validate()
    bc.encode()
    decomposed = bc.decompose()
    runs = []
    total_modules = 0
    for ch in decomposed:
        if "A" <= ch <= "Z":
            m = ord(ch) - ord("A") + 1
            runs.append((True, m))
            total_modules += m
        elif "a" <= ch <= "z":
            m = ord(ch) - ord("a") + 1
            runs.append((False, m))
            total_modules += m
    return runs, total_modules


def _image_to_escpos_gs_v_0(gray_img, band_height=200):
    """
    Convert a grayscale Pillow image (0=black ink, 255=white paper) into
    band-chunked ESC/POS GS v 0 raw raster commands.
    CRITICAL: ESC/POS GS v 0 polarity is 1-bit = BLACK dot, 0-bit = WHITE dot!
    """
    w, h = gray_img.size
    # Pad width up to multiple of 8 dots
    pad_w = int(math.ceil(w / 8.0) * 8)
    if pad_w != w:
        padded = Image.new("L", (pad_w, h), 255)
        padded.paste(gray_img, (0, 0))
        gray_img = padded
        w = pad_w

    # Pure 1-bit threshold INVERTED for ESC/POS polarity:
    # dark pixel (< 185) -> 255 (bit 1 = burn black), light pixel -> 0 (bit 0 = white paper)
    mono = gray_img.point(lambda p: 255 if p < 185 else 0, "1")
    width_bytes = w // 8
    xL = width_bytes & 0xFF
    xH = (width_bytes >> 8) & 0xFF

    chunks = []
    for y0 in range(0, h, band_height):
        bh = min(band_height, h - y0)
        band = mono.crop((0, y0, w, y0 + bh))
        yL = bh & 0xFF
        yH = (bh >> 8) & 0xFF
        header = bytes([0x1D, 0x76, 0x30, 0x00, xL, xH, yL, yH])
        chunks.append(header + band.tobytes())
    return b"".join(chunks)


# ---------------------------------------------------------------------------
# 203-DPI 1-Bit Thermal Receipt Renderer for POS-80C (and 58mm Printers)
# ---------------------------------------------------------------------------
class EscPosReceiptBuilder:
    def __init__(self, width_mm=72.0, rtl=True):
        self.w_mm = max(40.0, min(110.0, float(width_mm or 72.0)))
        # Exact 203-DPI dot width rounded to multiple of 8 dots (72mm -> 576 dots, 48mm -> 384 dots)
        self.w = int(round((self.w_mm * 8.0) / 8.0)) * 8
        self.is_narrow = (self.w < 460)
        self.rtl = bool(rtl)
        self.scale = self.w / 576.0
        self.margin_x = max(8, int(round(12 * self.scale)))
        self.x_left = self.margin_x
        self.x_right = self.w - self.margin_x
        self.content_w = self.x_right - self.x_left
        self.font_bold_path = _find_ttf_font(bold=True)
        self.font_reg_path = _find_ttf_font(bold=False) or self.font_bold_path
        self._font_cache = {}

    def _px(self, base_576):
        return max(12, int(round(base_576 * self.scale)))

    def _font(self, px, bold=True):
        key = (px, bool(bold))
        if key not in self._font_cache:
            path = self.font_bold_path if bold else self.font_reg_path
            self._font_cache[key] = ImageFont.truetype(path, px) if path else ImageFont.load_default()
        return self._font_cache[key]

    def _wrap_text(self, text, px, max_w, bold=True):
        raw = " ".join((text or "").split())
        if not raw:
            return []
        font = self._font(px, bold=bold)
        path = self.font_bold_path if bold else self.font_reg_path
        words = raw.split(" ")
        lines = []
        current = ""
        for word in words:
            cand = f"{current} {word}".strip() if current else word
            rt, direction = _prepare_pillow_text(cand, path)
            _, _, tw, _ = _measure_text(font, rt, direction=direction)
            if tw <= max_w:
                current = cand
            else:
                if current:
                    lines.append(current)
                rt_w, dir_w = _prepare_pillow_text(word, path)
                _, _, ww, _ = _measure_text(font, rt_w, direction=dir_w)
                if ww > max_w:
                    chunk = ""
                    for ch in word:
                        c_try = chunk + ch
                        rt_c, dir_c = _prepare_pillow_text(c_try, path)
                        _, _, cw, _ = _measure_text(font, rt_c, direction=dir_c)
                        if cw <= max_w:
                            chunk = c_try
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

    def _draw_text_line(self, draw, text, px, y, align="center", x_left=None, x_right=None, bold=True):
        xl = self.x_left if x_left is None else int(x_left)
        xr = self.x_right if x_right is None else int(x_right)
        box_w = max(8, xr - xl)
        font = self._font(px, bold=bold)
        path = self.font_bold_path if bold else self.font_reg_path
        rt, direction = _prepare_pillow_text(text, path)
        bx0, by0, tw, th = _measure_text(font, rt, direction=direction)
        if draw is not None:
            if align == "center":
                dx = xl + max(0, (box_w - tw) // 2) - bx0
            elif align == "right":
                dx = xr - tw - bx0
            else:
                dx = xl - bx0
            dy = int(y) - by0
            _draw_pillow_text(draw, (dx, dy), rt, font=font, fill=0, direction=direction)
        return th

    def _draw_barcode(self, draw, value, y, height_px):
        runs, total_modules = _encode_code128_modules(value)
        if not runs or total_modules <= 0:
            return 0
        quiet = max(12, int(round(18 * self.scale)))
        avail_w = max(40, self.content_w - 2 * quiet)
        narrow = max(1, min(4, avail_w // total_modules))
        bc_w = total_modules * narrow
        x = self.x_left + max(0, (self.content_w - bc_w) // 2)
        if draw is not None:
            cur_x = x
            y0 = int(y)
            y1 = int(y + height_px)
            for is_bar, mods in runs:
                w = mods * narrow
                if is_bar:
                    draw.rectangle([cur_x, y0, cur_x + w - 1, y1], fill=0)
                cur_x += w
        return height_px

    def _render_canvas(self, data, slip_only=False):
        """Two-pass exact-height 1-bit Pillow canvas builder."""
        total_h = self._draw_or_measure(None, data, slip_only=slip_only)
        total_h = max(64, int(math.ceil(total_h)))
        img = Image.new("L", (self.w, total_h), 255)
        draw = ImageDraw.Draw(img)
        self._draw_or_measure(draw, data, slip_only=slip_only, base_img=img)
        return img

    def build_escpos(self, data, auto_cut=True, copies=1, slip_only=False):
        if not Image:
            return ESC_INIT + b"Pillow not installed on server\n\n\n"
        img = self._render_canvas(data, slip_only=slip_only)
        raster_bytes = _image_to_escpos_gs_v_0(img, band_height=200)
        one_copy = ESC_INIT + ESC_ALIGN_CENTER + raster_bytes + ESC_FEED_4
        if auto_cut:
            one_copy += GS_CUT_PARTIAL
        cnt = max(1, min(99, int(copies or 1)))
        return one_copy * cnt

    def _draw_or_measure(self, draw, data, slip_only=False, base_img=None):
        y = 14

        def hline(thickness=2, dashed=False, pad_top=10, pad_bot=12):
            nonlocal y
            y += pad_top
            if draw is not None:
                if dashed:
                    dash_w = 12
                    gap_w = 8
                    cx = self.x_left
                    while cx < self.x_right:
                        ex = min(cx + dash_w, self.x_right)
                        draw.rectangle([cx, y, ex, y + thickness - 1], fill=0)
                        cx += dash_w + gap_w
                else:
                    draw.rectangle([self.x_left, y, self.x_right, y + thickness - 1], fill=0)
            y += thickness + pad_bot

        def centered_block(text, px, bold=True, gap_after=10):
            nonlocal y
            if not text:
                return
            lines = self._wrap_text(text, px, self.content_w, bold=bold)
            for ln in lines:
                th = self._draw_text_line(draw, ln, px, y, align="center", bold=bold)
                y += th + max(5, int(px * 0.28))
            y += gap_after

        if slip_only:
            y += 10
            centered_block(data.get("company_name"), self._px(34), bold=True, gap_after=14)
            centered_block(data.get("doc_name"), self._px(26), bold=True, gap_after=16)
            bc_h = self._draw_barcode(draw, data.get("doc_name"), y, int(round(120 * self.scale)))
            y += bc_h + 18
            return y

        # 1. Company Logo (1-bit thresholded)
        logo_img = data.get("logo_img")
        if logo_img is not None:
            lw, lh = logo_img.size
            if base_img is not None:
                lx = max(0, (self.w - lw) // 2)
                base_img.paste(logo_img, (lx, int(y)))
            y += lh + 14

        # 2. Company Name, Phones, Invoice Number
        centered_block(data.get("company_name"), self._px(34), bold=True, gap_after=8)
        if data.get("phones"):
            centered_block(data["phones"], self._px(21), bold=True, gap_after=10)
        centered_block(data.get("doc_name"), self._px(25), bold=True, gap_after=10)

        # 3. Exact-Dot Code 128 Barcode
        bc_h = self._draw_barcode(draw, data.get("doc_name"), y, int(round(92 * self.scale)))
        if bc_h:
            y += bc_h + 14

        # 4. Date, Customer, Employee
        if data.get("date_line"):
            centered_block(data["date_line"], self._px(20), bold=True, gap_after=10)

        meta_px = self._px(23)
        align_main = "right" if self.rtl else "left"
        if data.get("customer_name"):
            lbl = "العميل" if self.rtl else "Customer"
            for ln in self._wrap_text(f"{lbl}: {data['customer_name']}", meta_px, self.content_w, bold=True):
                th = self._draw_text_line(draw, ln, meta_px, y, align=align_main, bold=True)
                y += th + 7
            y += 4
        if data.get("employee_name"):
            lbl = "الموظف" if self.rtl else "Employee"
            for ln in self._wrap_text(f"{lbl}: {data['employee_name']}", meta_px, self.content_w, bold=True):
                th = self._draw_text_line(draw, ln, meta_px, y, align=align_main, bold=True)
                y += th + 7
            y += 4

        hline(thickness=3, dashed=True, pad_top=8, pad_bot=14)

        # 5. Items Table
        w_item = int(self.content_w * 0.43)
        w_col2 = int(self.content_w * 0.16)
        w_qty = int(self.content_w * 0.16)
        w_tot = self.content_w - w_item - w_col2 - w_qty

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
        h_px = self._px(21)
        th0 = self._draw_text_line(draw, headers[0], h_px, y, align=align_main, x_left=x_it_l, x_right=x_it_r, bold=True)
        self._draw_text_line(draw, headers[1], h_px, y, align="center", x_left=x_c2_l, x_right=x_c2_r, bold=True)
        self._draw_text_line(draw, headers[2], h_px, y, align="center", x_left=x_qty_l, x_right=x_qty_r, bold=True)
        self._draw_text_line(draw, headers[3], h_px, y, align="center" if self.rtl else "right", x_left=x_tot_l, x_right=x_tot_r, bold=True)
        y += th0 + 6
        hline(thickness=3, dashed=False, pad_top=4, pad_bot=10)

        item_px = self._px(21)
        attr_px = self._px(17)
        num_px = self._px(20)
        rows = data.get("rows", [])

        for r_idx, row in enumerate(rows):
            name_lines = self._wrap_text(row.get("name", ""), item_px, max(40, w_item - 8), bold=True)
            attr_lines = self._wrap_text(row.get("attrs", ""), attr_px, max(40, w_item - 8), bold=False)

            cur_y = y
            for ln in name_lines:
                th = self._draw_text_line(draw, ln, item_px, cur_y, align=align_main, x_left=x_it_l, x_right=x_it_r, bold=True)
                cur_y += th + 5
            for ln in attr_lines:
                th = self._draw_text_line(draw, ln, attr_px, cur_y, align=align_main, x_left=x_it_l, x_right=x_it_r, bold=False)
                cur_y += th + 4

            # Numeric cells (shrink font if a long price/qty exceeds column width)
            num_h = num_px
            for val_str, xl, xr, amode in (
                (row.get("col2", ""), x_c2_l, x_c2_r, "center"),
                (row.get("qty", ""), x_qty_l, x_qty_r, "center"),
                (row.get("total", ""), x_tot_l, x_tot_r, "center" if self.rtl else "right"),
            ):
                if not val_str:
                    continue
                px_try = num_px
                avail = max(20, (xr - xl) - 4)
                while px_try > 12:
                    _, _, tw, _ = _measure_text(self._font(px_try, bold=True), val_str)
                    if tw <= avail:
                        break
                    px_try -= 1
                th = self._draw_text_line(draw, val_str, px_try, y, align=amode, x_left=xl, x_right=xr, bold=True)
                num_h = max(num_h, th)

            y = max(cur_y, y + num_h + 6) + 4
            if r_idx < len(rows) - 1:
                hline(thickness=1, dashed=False, pad_top=2, pad_bot=8)

        hline(thickness=3, dashed=False, pad_top=8, pad_bot=12)

        # 6. Totals Block
        for t_label, t_val, is_bold in data.get("totals", []):
            t_px = self._px(26 if is_bold else 23)
            if self.rtl:
                th1 = self._draw_text_line(draw, t_label, t_px, y, align="right", x_left=self.x_left, x_right=self.x_right, bold=is_bold)
                th2 = self._draw_text_line(draw, str(t_val), t_px, y, align="left", x_left=self.x_left + 4, x_right=self.x_right, bold=True)
            else:
                th1 = self._draw_text_line(draw, t_label, t_px, y, align="left", x_left=self.x_left, x_right=self.x_right, bold=is_bold)
                th2 = self._draw_text_line(draw, str(t_val), t_px, y, align="right", x_left=self.x_left, x_right=self.x_right - 4, bold=True)
            y += max(th1, th2) + 12

        y += 10

        # 7. Paid Stamp ("خالص الثمن" / boxed "FULLY PAID")
        paid_stamp = data.get("paid_stamp")
        if paid_stamp:
            s_px = self._px(34 if self.rtl else 28)
            box_h = int(s_px * 1.7)
            if draw is not None and data.get("paid_stamp_box"):
                bx1 = self.x_left + int(24 * self.scale)
                bx2 = self.x_right - int(24 * self.scale)
                draw.rectangle([bx1, y, bx2, y + box_h], outline=0, width=3)
            self._draw_text_line(draw, paid_stamp, s_px, y + int(box_h * 0.22), align="center", bold=True)
            y += box_h + 14

        # 8. Company Report Footer
        for f_line in data.get("footer_lines", []):
            centered_block(f_line, self._px(19), bold=True, gap_after=4)

        # 9. Printed Timestamp
        if data.get("printed_line"):
            y += 6
            centered_block(data["printed_line"], self._px(18), bold=False, gap_after=4)

        return y + 16


# ---------------------------------------------------------------------------
# Data Extraction for All 6 POS-80C Receipt Reports
# ---------------------------------------------------------------------------
def _build_header(company, builder, doc_name, date_line, printed_line,
                  customer_name=None, employee_name=None):
    logo_img = None
    if company.logo:
        logo_img = _prepare_logo_image(
            company.logo,
            max_w_px=int(builder.content_w * 0.78),
            max_h_px=int(round(160 * builder.scale)),
        )
    return {
        "logo_img": logo_img,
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


class EscPosReceiptController(http.Controller):

    @http.route("/acc_enhance/escpos_receipt", type="json", auth="user")
    def generate_escpos_receipt(self, report_name, doc_ids=None, width_mm=72.0,
                                auto_cut=True, copies=1):
        env = request.env
        company = env.company
        doc_ids = doc_ids or []
        copies_cnt = max(1, min(99, int(copies or 1)))
        now_dt = datetime.datetime.now()
        printed_str = _format_dt_en(now_dt, env)

        payloads = []
        doc_count = 0

        if report_name == "acc_enhance.escpos_receipt_test":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=True)
            data = _build_header(
                company, b,
                doc_name="INV/2026/000848",
                date_line=f"التاريخ {_format_dt_ar(now_dt, env)}",
                printed_line=printed_str,
                customer_name="عميل نقدي",
                employee_name=env.user.name,
            )
            data["headers"] = ("الصنف", "خصم", "كمية", "اجمالي")
            data["rows"] = [
                {"name": "سجاد كهرمان", "attrs": "3 x 4, كافيه", "col2": "20%", "qty": "1", "total": "3,504.89"},
                {"name": "طقم لحاف قطن مقلم 3 قطع", "attrs": "كبير, بيج", "col2": "", "qty": "2", "total": "2,400.00"},
            ]
            data["totals"] = [
                ("الاجمالي", "6,781.11", False),
                ("الخصم", "876.22", False),
                ("الاجمالي الصافي", "5,904.89", True),
                ("المدفوع", "5,904.89", True),
            ]
            data["paid_stamp"] = "خالص الثمن"
            payloads.append(b.build_escpos(data, auto_cut=auto_cut, copies=copies_cnt))
            doc_count += copies_cnt

        elif report_name == "acc_enhance.escpos_receipt_fresh_ar":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                emp = getattr(doc, "employee_id", False)
                data = _build_header(
                    comp, b,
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
                payloads.append(b.build_escpos(data, auto_cut=auto_cut, copies=copies_cnt))
                doc_count += copies_cnt

        elif report_name == "acc_enhance.escpos_receipt_wholesale_fresh_ar":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                data = _build_header(
                    comp, b,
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
                payloads.append(b.build_escpos(data, auto_cut=auto_cut, copies=copies_cnt))
                doc_count += copies_cnt

        elif report_name == "acc_enhance.escpos_receipt_wholesale_fresh_ar_pt":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                emp = getattr(doc, "employee_id", False)
                data = _build_header(
                    comp, b,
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
                main_slip = b.build_escpos(data, auto_cut=auto_cut, copies=1)
                barcode_slip = b.build_escpos(
                    {"company_name": comp.name or "", "doc_name": doc.name or ""},
                    auto_cut=auto_cut, copies=1, slip_only=True,
                )
                payloads.append((main_slip + barcode_slip) * copies_cnt)
                doc_count += copies_cnt

        elif report_name == "acc_enhance.escpos_receipt_fresh_ar_cn":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=True)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                credit_notes = env["account.move"].search([
                    ("move_type", "=", "out_refund"),
                    ("invoice_origin", "=", doc.name),
                    ("state", "=", "posted"),
                ])
                data = _build_header(
                    comp, b,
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
                payloads.append(b.build_escpos(data, auto_cut=auto_cut, copies=copies_cnt))
                doc_count += copies_cnt

        elif report_name == "acc_enhance.escpos_receipt_fresh_en":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=False)
            for doc in env["account.move"].browse(doc_ids):
                comp = doc.company_id or company
                data = _build_header(
                    comp, b,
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
                payloads.append(b.build_escpos(data, auto_cut=auto_cut, copies=copies_cnt))
                doc_count += copies_cnt

        elif report_name == "acc_enhance.escpos_receipt_fresh_sale_ar":
            b = EscPosReceiptBuilder(width_mm=width_mm, rtl=True)
            for doc in env["sale.order"].browse(doc_ids):
                comp = doc.company_id or company
                dt_src = doc.date_order or doc.create_date
                data = _build_header(
                    comp, b,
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
                payloads.append(b.build_escpos(data, auto_cut=auto_cut, copies=copies_cnt))
                doc_count += copies_cnt

        combined = b"".join(payloads)
        return {
            "escpos_base64": base64.b64encode(combined).decode("ascii"),
            "receipt_count": doc_count,
        }
