import datetime
import io
import math
import os
import re
import textwrap

from reportlab.graphics.barcode import code128
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from odoo import fields, http
from odoo.http import request

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except ImportError:
    arabic_reshaper = None
    bidi_get_display = None


# ---------------------------------------------------------------------------
# Thermal Printhead Grid Constants (Default: Zebra TLP 2844 = 203 DPI)
# Exported at module level for vector_receipt.py compatibility.
# ---------------------------------------------------------------------------
DPI_203 = 203.0
DOT_PT = 72.0 / DPI_203


def _snap_dot(val_pt, dot_pt=DOT_PT):
    return round(val_pt / dot_pt) * dot_pt


# ---------------------------------------------------------------------------
# Arabic Contextual Shaping + Visual RTL Reordering for ReportLab
# ---------------------------------------------------------------------------
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")

# base_char -> (isolated, final, initial, medial)
_ARABIC_FORMS = {
    "\u0621": ("\uFE80", "\uFE80", None, None),          # HAMZA
    "\u0622": ("\uFE81", "\uFE82", None, None),          # ALEF WITH MADDA
    "\u0623": ("\uFE83", "\uFE84", None, None),          # ALEF WITH HAMZA ABOVE
    "\u0624": ("\uFE85", "\uFE86", None, None),          # WAW WITH HAMZA
    "\u0625": ("\uFE87", "\uFE88", None, None),          # ALEF WITH HAMZA BELOW
    "\u0626": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),  # YEH WITH HAMZA
    "\u0627": ("\uFE8D", "\uFE8E", None, None),          # ALEF
    "\u0628": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"),  # BEH
    "\u0629": ("\uFE93", "\uFE94", None, None),          # TEH MARBUTA
    "\u062A": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"),  # TEH
    "\u062B": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),  # THEH
    "\u062C": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"),  # JEEM
    "\u062D": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),  # HAH
    "\u062E": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),  # KHAH
    "\u062F": ("\uFEA9", "\uFEAA", None, None),          # DAL
    "\u0630": ("\uFEAB", "\uFEAC", None, None),          # THAL
    "\u0631": ("\uFEAD", "\uFEAE", None, None),          # REH
    "\u0632": ("\uFEAF", "\uFEB0", None, None),          # ZAIN
    "\u0633": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"),  # SEEN
    "\u0634": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),  # SHEEN
    "\u0635": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"),  # SAD
    "\u0636": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),  # DAD
    "\u0637": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"),  # TAH
    "\u0638": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),  # ZAH
    "\u0639": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"),  # AIN
    "\u063A": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),  # GHAIN
    "\u0640": ("\u0640", "\u0640", "\u0640", "\u0640"),  # TATWEEL
    "\u0641": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"),  # FEH
    "\u0642": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),  # QAF
    "\u0643": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"),  # KAF
    "\u0644": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),  # LAM
    "\u0645": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"),  # MEEM
    "\u0646": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),  # NOON
    "\u0647": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),  # HEH
    "\u0648": ("\uFEED", "\uFEEE", None, None),          # WAW
    "\u0649": ("\uFEEF", "\uFEF0", None, None),          # ALEF MAKSURA
    "\u064A": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),  # YEH
}

_LAM_ALEF_LIGATURES = {
    "\u0622": ("\uFEF5", "\uFEF6"),
    "\u0623": ("\uFEF7", "\uFEF8"),
    "\u0625": ("\uFEF9", "\uFEFA"),
    "\u0627": ("\uFEFB", "\uFEFC"),
}

_MIRROR_PUNCT = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{"}


def _has_arabic(text):
    return bool(text and _ARABIC_RE.search(text))


def _shape_for_reportlab(text):
    if not text or not _has_arabic(text):
        return text or ""
    if arabic_reshaper and bidi_get_display:
        return bidi_get_display(arabic_reshaper.reshape(text))

    cleaned = re.sub(r"[\u064B-\u065F\u0670]", "", text)
    chars = list(cleaned)
    shaped = []
    i = 0
    n = len(chars)
    while i < n:
        ch = chars[i]
        if ch == "\u0644" and i + 1 < n and chars[i + 1] in _LAM_ALEF_LIGATURES:
            prev_ch = chars[i - 1] if i > 0 else None
            prev_connects = bool(prev_ch in _ARABIC_FORMS and _ARABIC_FORMS[prev_ch][2])
            lig_iso, lig_fin = _LAM_ALEF_LIGATURES[chars[i + 1]]
            shaped.append(lig_fin if prev_connects else lig_iso)
            i += 2
            continue

        forms = _ARABIC_FORMS.get(ch)
        if not forms:
            shaped.append(_MIRROR_PUNCT.get(ch, ch))
            i += 1
            continue

        prev_ch = chars[i - 1] if i > 0 else None
        next_ch = chars[i + 1] if i + 1 < n else None
        prev_connects = bool(prev_ch in _ARABIC_FORMS and _ARABIC_FORMS[prev_ch][2])
        next_connects = bool(next_ch in _ARABIC_FORMS and forms[2])

        if prev_connects and next_connects and forms[3]:
            shaped.append(forms[3])
        elif prev_connects and forms[1]:
            shaped.append(forms[1])
        elif next_connects and forms[2]:
            shaped.append(forms[2])
        else:
            shaped.append(forms[0])
        i += 1

    joined = "".join(shaped)
    tokens = re.findall(r"[A-Za-z0-9]+(?:[.,:/%\-+ ][A-Za-z0-9]+)*|[^A-Za-z0-9]+", joined)
    visual_parts = []
    for tok in reversed(tokens):
        if re.match(r"^[A-Za-z0-9]", tok):
            visual_parts.append(tok)
        else:
            visual_parts.append(tok[::-1])
    return "".join(visual_parts)


# ---------------------------------------------------------------------------
# Unicode Font Registration (English + Arabic in one TTFont)
# ---------------------------------------------------------------------------
_FONT_CACHE = {}


def _get_fonts():
    if _FONT_CACHE:
        return _FONT_CACHE["bold"], _FONT_CACHE["regular"]

    bold_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    reg_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]

    bold_name = "Helvetica-Bold"
    reg_name = "Helvetica"

    for path in bold_candidates:
        if os.path.exists(path):
            try:
                if "AccVecBold" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("AccVecBold", path))
                bold_name = "AccVecBold"
                break
            except Exception:
                continue

    for path in reg_candidates:
        if os.path.exists(path):
            try:
                if "AccVecReg" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("AccVecReg", path))
                reg_name = "AccVecReg"
                break
            except Exception:
                continue

    if reg_name == "Helvetica" and bold_name == "AccVecBold":
        reg_name = bold_name

    _FONT_CACHE["bold"] = bold_name
    _FONT_CACHE["regular"] = reg_name
    return bold_name, reg_name


# ---------------------------------------------------------------------------
# Low-Level Vector Drawing Helpers (Pure #000000 Black, Dot-Snapped at any DPI)
# ---------------------------------------------------------------------------
class VectorLabelCanvas:
    def __init__(self, pdf_canvas, width_mm, height_mm, dpi=203):
        self.c = pdf_canvas
        self.w_mm = max(15.0, min(300.0, float(width_mm)))
        self.h_mm = max(10.0, min(300.0, float(height_mm)))
        self.dpi = max(72, min(600, int(dpi or 203)))
        self.dot_pt = 72.0 / float(self.dpi)
        self.w = self.w_mm * mm
        self.h = self.h_mm * mm
        self.s_h = self.h_mm / 50.0
        self.s_w = self.w_mm / 100.0
        self.s_min = min(self.s_h, self.s_w)
        self.is_compact = (self.h_mm < 30.0 or self.w_mm < 60.0)
        self.font_bold, self.font_reg = _get_fonts()
        self.c.setPageSize((self.w, self.h))
        self.c.setFillColorRGB(0, 0, 0)
        self.c.setStrokeColorRGB(0, 0, 0)

    def _snap(self, val_pt):
        return round(val_pt / self.dot_pt) * self.dot_pt

    def _y(self, y_from_top):
        return self.h - y_from_top

    def fs(self, base_50mm, floor_pt=3.2):
        """Scale font size smoothly from 50mm-tall reference to any height_mm."""
        return max(floor_pt, base_50mm * (0.10 + 0.90 * self.s_h))

    def draw_border(self, pad_pt, stroke_dots):
        lw = stroke_dots * self.dot_pt
        x = self._snap(pad_pt)
        y = self._snap(pad_pt)
        w = self._snap(self.w - 2 * pad_pt)
        h = self._snap(self.h - 2 * pad_pt)
        self.c.setLineWidth(lw)
        self.c.setStrokeColorRGB(0, 0, 0)
        self.c.rect(x, y, w, h, stroke=1, fill=0)

    def hline(self, x1, x2, y_top, stroke_dots=1):
        lw = stroke_dots * self.dot_pt
        y = self._snap(self._y(y_top))
        self.c.setLineWidth(lw)
        self.c.setStrokeColorRGB(0, 0, 0)
        self.c.line(self._snap(x1), y, self._snap(x2), y)

    def vline(self, x, y_top1, y_top2, stroke_dots=1):
        lw = stroke_dots * self.dot_pt
        sx = self._snap(x)
        self.c.setLineWidth(lw)
        self.c.setStrokeColorRGB(0, 0, 0)
        self.c.line(sx, self._snap(self._y(y_top1)), sx, self._snap(self._y(y_top2)))

    def draw_text_centered(self, text, x1, x2, y_top, y_bottom, max_size,
                           min_size=3.2, bold=True, strikethrough=False):
        raw = " ".join((text or "").split())
        if not raw:
            return
        font_name = self.font_bold if bold else self.font_reg
        visual = _shape_for_reportlab(raw)
        h_pad = max(1.6, min(4.5, 4.0 * self.s_w))
        v_pad = max(0.8, min(2.4, 2.0 * self.s_h))
        avail_w = max(4.0, (x2 - x1) - h_pad)
        avail_h = max(3.5, (y_bottom - y_top) - v_pad)

        size = min(max_size, avail_h * 0.88)
        eff_min = min(min_size, size)
        while size > eff_min:
            tw = self.c.stringWidth(visual, font_name, size)
            if tw <= avail_w:
                break
            size -= 0.25

        tw = self.c.stringWidth(visual, font_name, size)
        if tw > avail_w and len(raw) > 4:
            trimmed = raw
            while len(trimmed) > 3:
                trimmed = trimmed[:-1]
                vis_try = _shape_for_reportlab(trimmed + "…")
                if self.c.stringWidth(vis_try, font_name, size) <= avail_w:
                    visual = vis_try
                    tw = self.c.stringWidth(visual, font_name, size)
                    break

        self.c.setFillColorRGB(0, 0, 0)
        self.c.setFont(font_name, size)
        cx = (x1 + x2) / 2.0
        cy_top = (y_top + y_bottom) / 2.0
        baseline_y = self._y(cy_top) - size * 0.33
        self.c.drawCentredString(cx, baseline_y, visual)

        if strikethrough:
            strike_dots = 1 if self.is_compact else 2
            strike_y = self._snap(baseline_y + size * 0.31)
            self.c.setLineWidth(strike_dots * self.dot_pt)
            self.c.setStrokeColorRGB(0, 0, 0)
            pad = max(1.0, min(3.0, 2.5 * self.s_w))
            self.c.line(cx - tw / 2.0 - pad, strike_y, cx + tw / 2.0 + pad, strike_y)

    def draw_wrapped_text(self, text, x1, x2, y_top, y_bottom, max_size,
                          min_size=3.2, max_lines=2, bold=True):
        raw = " ".join((text or "").split())
        if not raw:
            return
        font_name = self.font_bold if bold else self.font_reg
        h_pad = max(1.6, min(4.5, 4.0 * self.s_w))
        v_pad = max(0.8, min(2.4, 2.0 * self.s_h))
        avail_w = max(6.0, (x2 - x1) - h_pad)
        avail_h = max(5.0, (y_bottom - y_top) - v_pad)

        vis_single = _shape_for_reportlab(raw)
        if self.c.stringWidth(vis_single, font_name, min(max_size * 0.88, avail_h * 0.82)) <= avail_w:
            self.draw_text_centered(raw, x1, x2, y_top, y_bottom, max_size=max_size, min_size=min_size, bold=bold)
            return

        size = min(max_size, avail_h / (max_lines * 1.18))
        eff_min = min(min_size, size)
        lines = []
        while size >= eff_min:
            avg_char_w = max(size * 0.54, 1.0)
            est_chars = max(6, int(avail_w / avg_char_w))
            cand = textwrap.wrap(raw, width=est_chars, break_long_words=True, break_on_hyphens=False)
            if len(cand) <= max_lines:
                if all(self.c.stringWidth(_shape_for_reportlab(ln), font_name, size) <= avail_w for ln in cand):
                    lines = cand
                    break
            size -= 0.25

        if not lines:
            size = eff_min
            est_chars = max(6, int(avail_w / max(size * 0.56, 1.0)))
            all_lines = textwrap.wrap(raw, width=est_chars, break_long_words=True)
            lines = all_lines[:max_lines]
            if len(all_lines) > max_lines and lines:
                lines[-1] = lines[-1].rstrip() + "…"

        leading = size * 1.15
        total_h = leading * len(lines)
        start_top = y_top + max(0.0, (y_bottom - y_top - total_h) / 2.0)

        self.c.saveState()
        clip_p = self.c.beginPath()
        clip_p.rect(x1 + 0.5, self._y(y_bottom) + 0.5, max(1.0, (x2 - x1) - 1.0), max(1.0, (y_bottom - y_top) - 1.0))
        self.c.clipPath(clip_p, stroke=0, fill=0)

        self.c.setFillColorRGB(0, 0, 0)
        self.c.setFont(font_name, size)
        cx = (x1 + x2) / 2.0
        for idx, ln in enumerate(lines):
            vis_ln = _shape_for_reportlab(ln)
            if self.c.stringWidth(vis_ln, font_name, size) > avail_w:
                trimmed = ln
                while len(trimmed) > 3:
                    trimmed = trimmed[:-1].rstrip()
                    vis_try = _shape_for_reportlab(trimmed + "…")
                    if self.c.stringWidth(vis_try, font_name, size) <= avail_w:
                        vis_ln = vis_try
                        break
            row_mid_top = start_top + (idx + 0.5) * leading
            baseline_y = self._y(row_mid_top) - size * 0.33
            self.c.drawCentredString(cx, baseline_y, vis_ln)
        self.c.restoreState()

    def draw_code128(self, value, x1, x2, y_top, y_bottom):
        code = (value or "").strip()
        if not code:
            self.draw_text_centered("No barcode", x1, x2, y_top, y_bottom,
                                    max_size=self.fs(9.0, 4.0), bold=False)
            return

        box_w = x2 - x1
        quiet_pt = max(1.2, min(4.0, self.w_mm * 0.035)) * mm
        avail_w = max(18.0, box_w - 2.0 * quiet_pt)
        bar_h = self._snap(max(4.5 * mm, y_bottom - y_top))

        # Pick largest integer printer-dot barWidth that fits inside avail_w
        dpi_factor = self.dpi / 203.0
        max_dots = max(2, min(12, int(round((self.w_mm / 16.0) * dpi_factor))))
        chosen_bc = None
        for ndots in range(max_dots, 0, -1):
            bc = code128.Code128(code, barWidth=ndots * self.dot_pt, barHeight=bar_h, quiet=False)
            if bc.width <= avail_w:
                chosen_bc = bc
                break

        if chosen_bc is None:
            probe = code128.Code128(code, barWidth=self.dot_pt, barHeight=bar_h, quiet=False)
            scale = avail_w / max(probe.width, 1.0)
            chosen_bc = code128.Code128(code, barWidth=self.dot_pt * scale, barHeight=bar_h, quiet=False)

        bc_x = self._snap(x1 + (box_w - chosen_bc.width) / 2.0)
        bc_y = self._snap(self._y(y_bottom))
        self.c.setFillColorRGB(0, 0, 0)
        self.c.setStrokeColorRGB(0, 0, 0)
        chosen_bc.drawOn(self.c, bc_x, bc_y)


# ---------------------------------------------------------------------------
# Continuous Dynamic Label Layouts (Any width_mm × height_mm × dpi)
# ---------------------------------------------------------------------------
def _draw_product_label_page(pdf_canvas, width_mm, height_mm, dpi, company_name, barcode,
                             product_name, printed_on, show_price=False,
                             old_price=None, final_price=None):
    v = VectorLabelCanvas(pdf_canvas, width_mm, height_mm, dpi=dpi)
    pad = max(0.6, min(2.5, 1.8 * v.s_min)) * mm
    stroke = 1 if min(v.w_mm, v.h_mm) < 28.0 else 2
    x1, x2 = pad, v.w - pad
    y_outer_top, y_outer_bot = pad, v.h - pad
    inner_h = y_outer_bot - y_outer_top

    v.draw_border(pad, stroke_dots=stroke)

    if show_price:
        y1 = y_outer_top + inner_h * 0.16   # Row 1: Company Name
        y2 = y_outer_top + inner_h * 0.56   # Row 2: Vector Code 128 + Digits
        y3 = y_outer_top + inner_h * 0.72   # Row 3: Price (or Old / New)
        y4 = y_outer_top + inner_h * 0.90   # Row 4: Product Name (up to 2 lines)

        v.draw_text_centered(company_name, x1, x2, y_outer_top, y1,
                             max_size=v.fs(14.5, 4.5), min_size=v.fs(8.0, 3.4), bold=True)
        v.hline(x1, x2, y1, stroke)

        bc_pad_top = max(0.5, min(2.0, 1.5 * v.s_h)) * mm
        digits_h = max(1.8, min(6.0, 4.4 * v.s_h)) * mm
        bc_gap_bot = max(0.25, min(1.0, 0.7 * v.s_h)) * mm
        bc_top = y1 + bc_pad_top
        bc_bot = y2 - digits_h - bc_gap_bot
        v.draw_code128(barcode, x1, x2, bc_top, bc_bot)
        v.draw_text_centered(barcode, x1, x2, bc_bot + max(0.15, 0.4 * v.s_h) * mm, y2,
                             max_size=v.fs(10.5, 3.8), min_size=v.fs(7.0, 3.2), bold=True)
        v.hline(x1, x2, y2, stroke)

        if old_price is not None and final_price is not None and old_price > final_price:
            mid_x = (x1 + x2) / 2.0
            v.vline(mid_x, y2, y3, stroke)
            v.draw_text_centered(f"{final_price:,.2f}", x1, mid_x, y2, y3,
                                 max_size=v.fs(13.5, 4.5), min_size=v.fs(8.0, 3.5), bold=True)
            v.draw_text_centered(f"{old_price:,.2f}", mid_x, x2, y2, y3,
                                 max_size=v.fs(12.0, 4.2), min_size=v.fs(7.5, 3.3),
                                 bold=True, strikethrough=True)
        elif final_price is not None:
            v.draw_text_centered(f"{final_price:,.2f}", x1, x2, y2, y3,
                                 max_size=v.fs(14.0, 4.5), min_size=v.fs(8.0, 3.5), bold=True)
        v.hline(x1, x2, y3, stroke)

        v.draw_wrapped_text(product_name, x1, x2, y3, y4,
                            max_size=v.fs(12.0, 4.0), min_size=v.fs(7.5, 3.2),
                            max_lines=2, bold=True)
        v.hline(x1, x2, y4, stroke)

        ts_text = printed_on if v.w_mm < 65.0 else f"Printed on: {printed_on}"
        v.draw_text_centered(ts_text, x1, x2, y4, y_outer_bot,
                             max_size=v.fs(8.0, 3.4), min_size=v.fs(6.0, 2.9), bold=False)
    else:
        y1 = y_outer_top + inner_h * 0.17
        y2 = y_outer_top + inner_h * 0.64
        y3 = y_outer_top + inner_h * 0.89

        v.draw_text_centered(company_name, x1, x2, y_outer_top, y1,
                             max_size=v.fs(15.5, 4.8), min_size=v.fs(8.5, 3.6), bold=True)
        v.hline(x1, x2, y1, stroke)

        bc_pad_top = max(0.6, min(2.2, 1.8 * v.s_h)) * mm
        digits_h = max(2.0, min(6.5, 4.8 * v.s_h)) * mm
        bc_gap_bot = max(0.25, min(1.0, 0.8 * v.s_h)) * mm
        bc_top = y1 + bc_pad_top
        bc_bot = y2 - digits_h - bc_gap_bot
        v.draw_code128(barcode, x1, x2, bc_top, bc_bot)
        v.draw_text_centered(barcode, x1, x2, bc_bot + max(0.15, 0.4 * v.s_h) * mm, y2,
                             max_size=v.fs(11.0, 4.0), min_size=v.fs(7.5, 3.3), bold=True)
        v.hline(x1, x2, y2, stroke)

        v.draw_wrapped_text(product_name, x1, x2, y2, y3,
                            max_size=v.fs(13.5, 4.2), min_size=v.fs(8.0, 3.4),
                            max_lines=2, bold=True)
        v.hline(x1, x2, y3, stroke)

        ts_text = printed_on if v.w_mm < 65.0 else f"Printed on: {printed_on}"
        v.draw_text_centered(ts_text, x1, x2, y3, y_outer_bot,
                             max_size=v.fs(8.2, 3.5), min_size=v.fs(6.0, 3.0), bold=False)

    pdf_canvas.showPage()


def _draw_lot_label_page(pdf_canvas, width_mm, height_mm, dpi, company_name, lot_code,
                         product_name, footer_text, qty_label=None,
                         show_price=False, old_price=None, final_price=None):
    v = VectorLabelCanvas(pdf_canvas, width_mm, height_mm, dpi=dpi)
    pad = max(0.6, min(2.5, 1.8 * v.s_min)) * mm
    stroke = 1 if min(v.w_mm, v.h_mm) < 28.0 else 2
    x1, x2 = pad, v.w - pad
    y_outer_top, y_outer_bot = pad, v.h - pad
    inner_h = y_outer_bot - y_outer_top

    v.draw_border(pad, stroke_dots=stroke)

    if show_price:
        y1 = y_outer_top + inner_h * 0.15
        y2 = y_outer_top + inner_h * 0.54
        y3 = y_outer_top + inner_h * 0.72
        y4 = y_outer_top + inner_h * 0.88

        v.draw_text_centered(company_name, x1, x2, y_outer_top, y1,
                             max_size=v.fs(13.5, 4.3), min_size=v.fs(8.0, 3.3), bold=True)
        v.hline(x1, x2, y1, stroke)

        bc_x1, bc_x2 = x1, x2
        if qty_label:
            split_x = x1 + (x2 - x1) * 0.82
            v.draw_text_centered(qty_label, split_x, x2, y1, y2,
                                 max_size=v.fs(12.5, 4.2), min_size=v.fs(7.5, 3.3), bold=True)
            bc_x2 = split_x

        bc_pad_top = max(0.5, min(1.8, 1.4 * v.s_h)) * mm
        digits_h = max(1.7, min(5.6, 4.2 * v.s_h)) * mm
        bc_gap_bot = max(0.25, min(0.9, 0.6 * v.s_h)) * mm
        bc_top = y1 + bc_pad_top
        bc_bot = y2 - digits_h - bc_gap_bot
        v.draw_code128(lot_code, bc_x1, bc_x2, bc_top, bc_bot)
        v.draw_text_centered(lot_code, bc_x1, bc_x2, bc_bot + max(0.15, 0.4 * v.s_h) * mm, y2,
                             max_size=v.fs(10.0, 3.7), min_size=v.fs(7.0, 3.1), bold=True)
        v.hline(x1, x2, y2, stroke)

        v.draw_wrapped_text(product_name, x1, x2, y2, y3,
                            max_size=v.fs(11.5, 3.9), min_size=v.fs(7.5, 3.2),
                            max_lines=2, bold=True)
        v.hline(x1, x2, y3, stroke)

        if old_price is not None and final_price is not None and old_price > final_price:
            mid_x = (x1 + x2) / 2.0
            v.vline(mid_x, y3, y4, stroke)
            v.draw_text_centered(f"{final_price:,.2f}", x1, mid_x, y3, y4,
                                 max_size=v.fs(13.5, 4.4), min_size=v.fs(8.0, 3.4), bold=True)
            v.draw_text_centered(f"{old_price:,.2f}", mid_x, x2, y3, y4,
                                 max_size=v.fs(12.0, 4.1), min_size=v.fs(7.5, 3.2),
                                 bold=True, strikethrough=True)
        elif final_price is not None:
            v.draw_text_centered(f"{final_price:,.2f}", x1, x2, y3, y4,
                                 max_size=v.fs(14.0, 4.4), min_size=v.fs(8.0, 3.4), bold=True)
        v.hline(x1, x2, y4, stroke)

        v.draw_text_centered(footer_text, x1, x2, y4, y_outer_bot,
                             max_size=v.fs(7.8, 3.3), min_size=v.fs(5.8, 2.9), bold=False)
    else:
        y1 = y_outer_top + inner_h * 0.16
        y2 = y_outer_top + inner_h * 0.62
        y3 = y_outer_top + inner_h * 0.86

        v.draw_text_centered(company_name, x1, x2, y_outer_top, y1,
                             max_size=v.fs(14.5, 4.5), min_size=v.fs(8.5, 3.5), bold=True)
        v.hline(x1, x2, y1, stroke)

        bc_x1, bc_x2 = x1, x2
        if qty_label:
            split_x = x1 + (x2 - x1) * 0.78
            v.draw_text_centered(qty_label, split_x, x2, y1, y2,
                                 max_size=v.fs(12.0, 4.1), min_size=v.fs(7.5, 3.3), bold=True)
            bc_x2 = split_x

        bc_pad_top = max(0.55, min(2.0, 1.6 * v.s_h)) * mm
        digits_h = max(1.8, min(6.0, 4.4 * v.s_h)) * mm
        bc_gap_bot = max(0.25, min(0.95, 0.7 * v.s_h)) * mm
        bc_top = y1 + bc_pad_top
        bc_bot = y2 - digits_h - bc_gap_bot
        v.draw_code128(lot_code, bc_x1, bc_x2, bc_top, bc_bot)
        v.draw_text_centered(lot_code, bc_x1, bc_x2, bc_bot + max(0.15, 0.4 * v.s_h) * mm, y2,
                             max_size=v.fs(10.5, 3.8), min_size=v.fs(7.0, 3.2), bold=True)
        v.hline(x1, x2, y2, stroke)

        v.draw_wrapped_text(product_name, x1, x2, y2, y3,
                            max_size=v.fs(12.5, 4.1), min_size=v.fs(7.5, 3.3),
                            max_lines=2, bold=True)
        v.hline(x1, x2, y3, stroke)

        v.draw_text_centered(footer_text, x1, x2, y3, y_outer_bot,
                             max_size=v.fs(8.2, 3.4), min_size=v.fs(6.0, 2.9), bold=False)

    pdf_canvas.showPage()



def _format_currency_vec(amount, currency):
    val_str = "{:,.2f}".format(round(float(amount or 0.0), 2))
    if not currency:
        return val_str
    sym = (currency.symbol or "").strip()
    if not sym:
        return val_str
    if getattr(currency, "position", "after") == "before":
        return f"{sym} {val_str}"
    return f"{val_str} {sym}"


def _draw_carpet_label_page(pdf_canvas, width_mm, height_mm, dpi, product_name,
                            attr_text, old_price_text, discount_text, final_price_text):
    """Draw 5-row Carpet Label as pure 203-DPI vector PDF (strictly 1 page, rotated 270 deg if horizontal)."""
    w_mm = max(15.0, min(300.0, float(width_mm)))
    h_mm = max(10.0, min(300.0, float(height_mm)))
    rotate_ccw = (w_mm >= h_mm)

    pdf_canvas.setPageSize((w_mm * mm, h_mm * mm))
    pdf_canvas.saveState()
    if rotate_ccw:
        pdf_canvas.translate(w_mm * mm, 0)
        pdf_canvas.rotate(90)
        card_w_mm, card_h_mm = h_mm, w_mm
    else:
        card_w_mm, card_h_mm = w_mm, h_mm

    v = VectorLabelCanvas(pdf_canvas, card_w_mm, card_h_mm, dpi=dpi)
    pdf_canvas.setPageSize((w_mm * mm, h_mm * mm))

    pad_x = max(1.2, min(3.5, card_w_mm * 0.04)) * mm
    pad_y = max(1.2, min(3.5, card_h_mm * 0.025)) * mm
    stroke = 2 if min(card_w_mm, card_h_mm) >= 30.0 else 1

    x1, x2 = pad_x, v.w - pad_x
    yt, yb = pad_y, v.h - pad_y
    inner_h = yb - yt

    weights = [0.25, 0.20, 0.18, 0.15, 0.22]
    y_pts = [yt]
    for wt in weights:
        y_pts.append(y_pts[-1] + inner_h * wt)

    scale_base = card_h_mm / 69.0
    v.draw_wrapped_text(product_name, x1, x2, y_pts[0], y_pts[1],
                        max_size=max(5.5, 12.5 * scale_base), min_size=4.2, max_lines=2, bold=True)
    v.hline(x1, x2, y_pts[1], stroke)

    v.draw_wrapped_text(attr_text, x1, x2, y_pts[1], y_pts[2],
                        max_size=max(5.2, 11.0 * scale_base), min_size=4.0, max_lines=2, bold=True)
    v.hline(x1, x2, y_pts[2], stroke)

    v.draw_text_centered(old_price_text, x1, x2, y_pts[2], y_pts[3],
                         max_size=max(5.5, 12.0 * scale_base), min_size=4.2, bold=True)
    v.hline(x1, x2, y_pts[3], stroke)

    v.draw_text_centered(discount_text, x1, x2, y_pts[3], y_pts[4],
                         max_size=max(5.5, 11.5 * scale_base), min_size=4.2, bold=True)
    v.hline(x1, x2, y_pts[4], stroke)

    v.draw_text_centered(final_price_text, x1, x2, y_pts[4], y_pts[5],
                         max_size=max(6.0, 14.0 * scale_base), min_size=4.5, bold=True)

    pdf_canvas.restoreState()
    pdf_canvas.showPage()


def _company_footer(company):
    parts = [p for p in [company.city, company.street, company.website, company.phone] if p]
    return " - ".join(parts)


def _variant_display_name(product):
    if product.product_tmpl_id.attribute_line_ids and product.product_template_attribute_value_ids:
        attrs = " - ".join(val.name for val in product.product_template_attribute_value_ids)
        return f"{product.product_tmpl_id.name} - {attrs}"
    return product.product_tmpl_id.name


def _resolve_label_dimensions(env, size_id=None, width_mm=None, height_mm=None, dpi=None, label_size=None):
    """Resolve (width_mm, height_mm, dpi) from DB size_id, explicit mm params, or legacy code."""
    if size_id and str(size_id).isdigit():
        rec = env["barcode.label.size"].sudo().browse(int(size_id))
        if rec.exists():
            return float(rec.width_mm), float(rec.height_mm), int(rec.dpi or 203)

    if width_mm is not None and height_mm is not None:
        try:
            w = max(15.0, min(300.0, float(width_mm)))
            h = max(10.0, min(300.0, float(height_mm)))
            d = max(72, min(600, int(dpi or 203)))
            return w, h, d
        except (TypeError, ValueError):
            pass

    if label_size == "4x2":
        return 40.0, 20.0, 203
    if label_size == "10x5":
        return 100.0, 50.0, 203
    if label_size and "x" in str(label_size).lower():
        parts = str(label_size).lower().split("x", 1)
        try:
            w = float(parts[0])
            h = float(parts[1])
            # Treat small values like "6x3" as cm -> mm
            if w <= 25 and h <= 25:
                w *= 10.0
                h *= 10.0
            return max(15.0, min(300.0, w)), max(10.0, min(300.0, h)), 203
        except ValueError:
            pass

    first = env["barcode.label.size"].sudo().search([], limit=1)
    if first:
        return float(first.width_mm), float(first.height_mm), int(first.dpi or 203)
    return 100.0, 50.0, 203


class VectorBarcodeController(http.Controller):

    # -----------------------------------------------------------------------
    # 203-DPI (or custom DPI) Vector PDF Generator for All 9 Barcode Reports
    # -----------------------------------------------------------------------
    @http.route("/acc_enhance/vector_barcode_pdf", type="http", auth="user", methods=["GET"])
    def generate_vector_barcode_pdf(self, report_name="", ids="", size_id=None,
                                    width_mm=None, height_mm=None, dpi=None,
                                    label_size=None, disposition="inline", **kw):
        env = request.env
        company = env.company
        w_mm, h_mm, target_dpi = _resolve_label_dimensions(
            env,
            size_id=size_id,
            width_mm=width_mm,
            height_mm=height_mm,
            dpi=dpi,
            label_size=label_size,
        )
        disp = "attachment" if disposition == "attachment" else "inline"

        doc_ids = []
        if ids:
            for part in str(ids).split(","):
                part = part.strip()
                if part.isdigit():
                    doc_ids.append(int(part))

        now_local = fields.Datetime.context_timestamp(env.user, datetime.datetime.now())
        ts_fmt = "%Y-%m-%d %I:%M %p" if w_mm < 65.0 else "%Y-%m-%d %I:%M:%S %p"
        printed_on = now_local.strftime(ts_fmt)

        buf = io.BytesIO()
        pdf = canvas.Canvas(buf, pagesize=(w_mm * mm, h_mm * mm))
        pdf.setTitle(f"Barcode Labels ({'%g' % w_mm}x{'%g' % h_mm} mm - {target_dpi} DPI Vector)")

        page_count = 0

        if report_name == "acc_enhance.vector_pdf_test":
            _draw_product_label_page(
                pdf, w_mm, h_mm, target_dpi,
                company_name=company.name or "Arafa Mall",
                barcode="9900000848",
                product_name="Striped Cotton Duvet Cover 3 Pcs - Cafe",
                printed_on=printed_on,
                show_price=True,
                old_price=4381.11,
                final_price=3504.89,
            )
            page_count += 1
            _draw_lot_label_page(
                pdf, w_mm, h_mm, target_dpi,
                company_name=company.name or "بنزايون عرفة",
                lot_code="9900000848",
                product_name="سجاد كهرمان - 3 x 4",
                footer_text=_company_footer(company) or "شبين الكوم - 78 شارع الجلاء",
                qty_label=None,
                show_price=True,
                old_price=4381.11,
                final_price=3504.89,
            )
            page_count += 1

        elif report_name == "acc_enhance.report_productlabel_custom":
            for prod in env["product.template"].browse(doc_ids):
                list_p = float(prod.list_price or 0.0)
                disc_p = float(getattr(prod, "price_after_discount", list_p) or 0.0)
                _draw_product_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    company.name or "", prod.barcode or "", prod.display_name or "",
                    printed_on, show_price=True,
                    old_price=list_p if list_p > disc_p else None,
                    final_price=disc_p,
                )
                page_count += 1

        elif report_name == "acc_enhance.report_productlabel_custom2":
            for prod in env["product.template"].browse(doc_ids):
                _draw_product_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    company.name or "", prod.barcode or "", prod.display_name or "",
                    printed_on, show_price=True,
                    old_price=None, final_price=float(prod.list_price or 0.0),
                )
                page_count += 1

        elif report_name == "acc_enhance.report_pt_barcode_noprice":
            for prod in env["product.template"].browse(doc_ids):
                _draw_product_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    company.name or "", prod.barcode or "", prod.display_name or "",
                    printed_on, show_price=False,
                )
                page_count += 1

        elif report_name == "acc_enhance.report_pplabel_custom":
            for prod in env["product.product"].browse(doc_ids):
                list_p = float(prod.list_price or 0.0)
                disc_p = float(getattr(prod, "price_after_discount", list_p) or 0.0)
                qf = float(getattr(prod, "qf_value", 1.0) or 1.0)
                unit_p = float(getattr(prod, "unit_price", disc_p) or 0.0)
                _draw_product_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    company.name or "", prod.barcode or "", _variant_display_name(prod),
                    printed_on, show_price=True,
                    old_price=(list_p * qf) if list_p > disc_p else None,
                    final_price=unit_p,
                )
                page_count += 1

        elif report_name == "acc_enhance.report_pplabel_custom2":
            for prod in env["product.product"].browse(doc_ids):
                unit_bd = float(getattr(prod, "unit_price_bd", prod.lst_price) or 0.0)
                _draw_product_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    company.name or "", prod.barcode or "", _variant_display_name(prod),
                    printed_on, show_price=True,
                    old_price=None, final_price=unit_bd,
                )
                page_count += 1

        elif report_name == "acc_enhance.report_pp_barcode_noprice":
            for prod in env["product.product"].browse(doc_ids):
                _draw_product_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    company.name or "", prod.barcode or "", _variant_display_name(prod),
                    printed_on, show_price=False,
                )
                page_count += 1

        elif report_name in ("acc_enhance.picking_barcode_template", "acc_enhance.barcode_template"):
            if report_name == "acc_enhance.picking_barcode_template":
                move_lines = env["stock.picking"].browse(doc_ids).mapped("move_line_ids")
            else:
                move_lines = env["stock.move.line"].browse(doc_ids)

            for ml in move_lines:
                comp = ml.company_id or company
                qty_lbl = None
                if round(ml.qty_done or 0.0, 1) > 1:
                    qty_lbl = f"{round(ml.qty_done, 1)} {ml.product_uom_id.name}"
                pname = ml.product_id.name
                if ml.product_id.product_template_attribute_value_ids:
                    pname += " - " + " - ".join(a.name for a in ml.product_id.product_template_attribute_value_ids)
                _draw_lot_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    comp.name or "", ml.lot_name or (ml.lot_id.name if ml.lot_id else ""),
                    pname, _company_footer(comp), qty_label=qty_lbl, show_price=False,
                )
                page_count += 1

        elif report_name == "acc_enhance.barcode_lot_template":
            for lot in env["stock.lot"].browse(doc_ids):
                comp = lot.company_id or company
                qty = float(lot.product_qty or 0.0)
                qty_lbl = str(round(qty, 2)).rstrip("0").rstrip(".") if round(qty) > 1 else None
                pname = lot.product_id.name
                if lot.product_id.product_template_attribute_value_ids:
                    pname += " - " + " - ".join(a.name for a in lot.product_id.product_template_attribute_value_ids)
                disc = float(getattr(lot.product_id, "product_discount", 0.0) or 0.0)
                unit_bd = float(getattr(lot.product_id, "unit_price_bd", 0.0) or 0.0)
                unit_final = float(getattr(lot.product_id, "unit_price", 0.0) or 0.0)
                _draw_lot_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    comp.name or "", lot.name or "", pname, _company_footer(comp),
                    qty_label=qty_lbl, show_price=True,
                    old_price=(qty * unit_bd) if disc > 0 else None,
                    final_price=(qty * unit_final),
                )
                page_count += 1

        elif report_name == "acc_enhance.report_productlabel_mall":
            for prod in env["product.product"].browse(doc_ids):
                comp = prod.company_id or company
                curr = comp.currency_id or company.currency_id
                attrs = (
                    " ".join(v.name for v in prod.product_template_attribute_value_ids if v.name)
                    if prod.product_template_attribute_value_ids
                    else (prod.uom_id.name if prod.uom_id else "")
                )
                qf = float(getattr(prod, "qf_value", 1.0) or 1.0)
                lst_p = float(prod.lst_price or 0.0)
                disc_pct = round(float(getattr(prod, "product_discount", 0.0) or 0.0), 2)
                unit_p = float(getattr(prod, "unit_price", lst_p) or 0.0)
                _draw_carpet_label_page(
                    pdf, w_mm, h_mm, target_dpi,
                    product_name=prod.name or "",
                    attr_text=attrs,
                    old_price_text=_format_currency_vec(round(qf * lst_p, 2), curr),
                    discount_text=f"{'%g' % disc_pct} %",
                    final_price_text=_format_currency_vec(round(unit_p, 2), curr),
                )
                page_count += 1

        if page_count == 0:
            _draw_product_label_page(
                pdf, w_mm, h_mm, target_dpi,
                company.name or "", "", "No records selected",
                printed_on, show_price=False,
            )

        pdf.save()
        pdf_bytes = buf.getvalue()
        buf.close()

        safe_slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", report_name.split(".")[-1] or "barcode")
        dim_slug = f"{'%g' % w_mm}x{'%g' % h_mm}mm"
        filename = f"{safe_slug}_{dim_slug}.pdf"
        return request.make_response(
            pdf_bytes,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Length", str(len(pdf_bytes))),
                ("Content-Disposition", f'{disp}; filename="{filename}"'),
                ("Cache-Control", "no-store"),
            ],
        )
