import base64
import datetime
import math
import os
import re
import subprocess
import tempfile
import textwrap

from odoo import _, fields, http
from odoo.http import request

try:
    from PIL import Image, ImageDraw, ImageFont, features as pil_features
except ImportError:
    Image = None
    ImageDraw = None
    ImageFont = None
    pil_features = None

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except ImportError:
    arabic_reshaper = None
    bidi_get_display = None


# ---------------------------------------------------------------------------
# Arabic Detection, Shaping & Font Helpers (Shared with escpos_receipt.py)
# ---------------------------------------------------------------------------
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")

_ARABIC_FORMS = {
    "\u0621": ("\uFE80", "\uFE80", None, None),
    "\u0622": ("\uFE81", "\uFE82", None, None),
    "\u0623": ("\uFE83", "\uFE84", None, None),
    "\u0624": ("\uFE85", "\uFE86", None, None),
    "\u0625": ("\uFE87", "\uFE88", None, None),
    "\u0626": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),
    "\u0627": ("\uFE8D", "\uFE8E", None, None),
    "\u0628": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"),
    "\u0629": ("\uFE93", "\uFE94", None, None),
    "\u062A": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"),
    "\u062B": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),
    "\u062C": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"),
    "\u062D": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),
    "\u062E": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),
    "\u062F": ("\uFEA9", "\uFEAA", None, None),
    "\u0630": ("\uFEAB", "\uFEAC", None, None),
    "\u0631": ("\uFEAD", "\uFEAE", None, None),
    "\u0632": ("\uFEAF", "\uFEB0", None, None),
    "\u0633": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"),
    "\u0634": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),
    "\u0635": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"),
    "\u0636": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),
    "\u0637": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"),
    "\u0638": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),
    "\u0639": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"),
    "\u063A": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),
    "\u0640": ("\u0640", "\u0640", "\u0640", "\u0640"),
    "\u0641": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"),
    "\u0642": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),
    "\u0643": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"),
    "\u0644": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),
    "\u0645": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"),
    "\u0646": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),
    "\u0647": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),
    "\u0648": ("\uFEED", "\uFEEE", None, None),
    "\u0649": ("\uFEEF", "\uFEF0", None, None),
    "\u064A": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),
}

_LAM_ALEF_LIGATURES = {
    "\u0622": ("\uFEF5", "\uFEF6"),
    "\u0623": ("\uFEF7", "\uFEF8"),
    "\u0625": ("\uFEF9", "\uFEFA"),
    "\u0627": ("\uFEFB", "\uFEFC"),
}

_MIRROR_PUNCT = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{"}


def _has_raqm():
    if not pil_features:
        return False
    try:
        return bool(pil_features.check("raqm"))
    except Exception:
        return False


def _has_arabic(text):
    return bool(text and _ARABIC_RE.search(text))


def _shape_arabic_visual(text):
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


def _find_ttf_font(bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _prepare_pillow_text(text, font_path):
    """Avoid double-reversing Arabic when Pillow has libraqm enabled."""
    use_raqm = bool(font_path and _has_raqm())
    is_arabic = _has_arabic(text)
    if use_raqm:
        render_text = re.sub(r"[\u064B-\u065F\u0670]", "", text or "")
        direction = "rtl" if is_arabic else None
    else:
        render_text = _shape_arabic_visual(text)
        direction = None
    return render_text, direction


def _measure_text(font, text, direction=None):
    if hasattr(font, "getbbox"):
        if direction:
            try:
                bbox = font.getbbox(text, direction=direction)
            except TypeError:
                bbox = font.getbbox(text)
        else:
            bbox = font.getbbox(text)
        return (bbox[0], bbox[1], max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1]))
    w, h = font.getsize(text)
    return (0, 0, max(1, w), max(1, h))


def _draw_pillow_text(draw, xy, text, font, fill=0, direction=None):
    if direction:
        try:
            draw.text(xy, text, font=font, fill=fill, direction=direction)
            return
        except TypeError:
            pass
    draw.text(xy, text, font=font, fill=fill)


# ---------------------------------------------------------------------------
# QZ Tray Digital Signing (Auto-generated 2048-bit RSA + 10-year X.509 Cert)
# Compatible with QZ Tray 2.1.6 (32-bit Windows) and 2.2+ (64-bit Windows)
# ---------------------------------------------------------------------------
_PARAM_QZ_CERT = "acc_enhance.qz_certificate_pem"
_PARAM_QZ_KEY = "acc_enhance.qz_private_key_pem"


def _generate_self_signed_cert_and_key(common_name="Odoo QZ Printer"):
    cn = (common_name or "Odoo QZ Printer").strip()
    if not cn.isascii():
        cn = "Odoo QZ Printer"
    cn = cn[:60]

    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, cn),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, cn),
        ])
        now = datetime.datetime.utcnow()
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(private_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(private_key, hashes.SHA256())
        )
        cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
        key_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("ascii")
        return cert_pem, key_pem
    except Exception:
        pass

    with tempfile.TemporaryDirectory() as tmpdir:
        key_file = os.path.join(tmpdir, "private.key")
        cert_file = os.path.join(tmpdir, "override.crt")
        safe_cn = re.sub(r"[^A-Za-z0-9 ._-]", "", cn) or "Odoo QZ Printer"
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048",
                "-keyout", key_file, "-out", cert_file,
                "-days", "3650", "-nodes",
                "-subj", f"/CN={safe_cn}/O={safe_cn}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with open(cert_file, "r", encoding="ascii") as cf:
            cert_pem = cf.read()
        with open(key_file, "r", encoding="ascii") as kf:
            key_pem = kf.read()
        return cert_pem, key_pem


def _get_or_create_qz_keypair(env):
    icp = env["ir.config_parameter"].sudo()
    cert_pem = icp.get_param(_PARAM_QZ_CERT)
    key_pem = icp.get_param(_PARAM_QZ_KEY)
    if cert_pem and key_pem and "BEGIN CERTIFICATE" in cert_pem and "BEGIN" in key_pem:
        return cert_pem, key_pem

    company_name = env.company.name if env.company else "Odoo QZ Printer"
    cert_pem, key_pem = _generate_self_signed_cert_and_key(company_name)
    icp.set_param(_PARAM_QZ_CERT, cert_pem)
    icp.set_param(_PARAM_QZ_KEY, key_pem)
    return cert_pem, key_pem


def _sign_qz_message_sha512(key_pem, to_sign):
    message = (to_sign or "").encode("utf-8")
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding

        private_key = serialization.load_pem_private_key(key_pem.encode("ascii"), password=None)
        signature = private_key.sign(message, padding.PKCS1v15(), hashes.SHA512())
        return base64.b64encode(signature).decode("ascii")
    except Exception:
        pass

    with tempfile.TemporaryDirectory() as tmpdir:
        key_file = os.path.join(tmpdir, "private.key")
        with open(key_file, "w", encoding="ascii") as kf:
            kf.write(key_pem)
        proc = subprocess.run(
            ["openssl", "dgst", "-sha512", "-sign", key_file],
            input=message,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return base64.b64encode(proc.stdout).decode("ascii")


# ---------------------------------------------------------------------------
# EPL2 Dynamic Label Builder (Any Width × Height × Gap × DPI, Native Multi-Copy)
# ---------------------------------------------------------------------------
# Built-in EPL2 monospace fonts: (char_pitch_dots, char_height_dots)
_EPL_FONTS = {
    1: (10, 12),
    2: (12, 16),
    3: (14, 20),
    4: (16, 24),
}


def _mm_to_dots(val_mm, dpi=203):
    # Zebra official 203-DPI EPL2 spec is 8 dots/mm (100mm=800, 50mm=400, 25mm=200)
    if int(dpi or 203) == 203:
        return int(round(float(val_mm) * 8.0))
    return int(round(float(val_mm) * float(dpi) / 25.4))


class EPLLabelBuilder:
    def __init__(self, width_mm, height_mm, gap_mm=3.0, dpi=203, speed=2, darkness=13):
        self.w_mm = max(15.0, min(300.0, float(width_mm)))
        self.h_mm = max(10.0, min(300.0, float(height_mm)))
        self.gap_mm = max(0.0, min(20.0, float(gap_mm if gap_mm is not None else 3.0)))
        self.dpi = max(72, min(600, int(dpi or 203)))
        self.w = max(80, _mm_to_dots(self.w_mm, self.dpi))
        self.h = max(60, _mm_to_dots(self.h_mm, self.dpi))
        self.gap = max(0, _mm_to_dots(self.gap_mm, self.dpi))
        self.s_h = self.h / 400.0
        self.s_w = self.w / 800.0
        self.s_min = min(self.s_h, self.s_w)
        self.speed = max(1, min(4, int(speed or 2)))
        self.darkness = max(0, min(15, int(darkness if darkness is not None else 13)))
        self.cmds = [
            b"N\n",
            f"q{self.w}\n".encode("ascii"),
            f"Q{self.h},{self.gap}\n".encode("ascii"),
            f"S{self.speed}\n".encode("ascii"),
            f"D{self.darkness}\n".encode("ascii"),
        ]

    @staticmethod
    def _esc(text):
        return (text or "").replace("\\", "\\\\").replace('"', '\\"')

    def box(self, x1, y1, thickness, x2, y2):
        self.cmds.append(f"X{int(x1)},{int(y1)},{int(thickness)},{int(x2)},{int(y2)}\n".encode("ascii"))

    def line(self, x, y, width, height):
        self.cmds.append(f"LO{int(x)},{int(y)},{max(1, int(width))},{max(1, int(height))}\n".encode("ascii"))

    def _draw_bitmap_text(self, text, x_left, x_right, y_top, y_bottom, px_size, bold=True):
        if not Image:
            return 0
        max_w = max(16, int(x_right - x_left - 4))
        max_h = max(10, int(y_bottom - y_top - 2))
        font_path = _find_ttf_font(bold=bold)
        render_text, direction = _prepare_pillow_text(text, font_path)

        cur_size = max(10, min(int(px_size), int(max_h * 0.92)))
        font = ImageFont.truetype(font_path, cur_size) if font_path else ImageFont.load_default()
        while cur_size > 10 and font_path:
            _, _, tw, th = _measure_text(font, render_text, direction=direction)
            if tw <= max_w and th <= max_h:
                break
            cur_size -= 1
            font = ImageFont.truetype(font_path, cur_size)

        bx0, by0, tw, th = _measure_text(font, render_text, direction=direction)
        # If still wider than box even at minimum font size, trim with ellipsis so it never overflows
        if tw > max_w and len(text or "") > 4:
            trimmed = (text or "").strip()
            while len(trimmed) > 3:
                trimmed = trimmed[:-1].rstrip()
                rt_try, dir_try = _prepare_pillow_text(trimmed + "…", font_path)
                bx0, by0, tw, th = _measure_text(font, rt_try, direction=dir_try)
                if tw <= max_w:
                    render_text, direction = rt_try, dir_try
                    break

        max_avail_w = max(8, min(int(x_right - x_left), self.w - max(0, int(x_left))))
        canvas_w = int(math.ceil(min(tw + 4, max_w) / 8.0) * 8)
        canvas_w = max(8, min(canvas_w, (max_avail_w // 8) * 8 or 8))
        canvas_h = max(8, min(th + 4, max_h))
        img = Image.new("L", (canvas_w, canvas_h), 255)
        draw = ImageDraw.Draw(img)

        draw_x = max(0, (canvas_w - tw) // 2) - bx0
        draw_y = max(0, (canvas_h - th) // 2) - by0
        _draw_pillow_text(draw, (draw_x, draw_y), render_text, font=font, fill=0, direction=direction)

        # Pure 1-bit threshold (zero dithering): EPL2 GW uses 0=black, 1=white
        mono = img.point(lambda p: 0 if p < 185 else 255, "1")
        width_bytes = canvas_w // 8

        gx = int(x_left + max(0, (x_right - x_left - canvas_w) // 2))
        gy = int(y_top + max(0, (y_bottom - y_top - canvas_h) // 2))
        gx = max(0, min(gx, max(0, self.w - canvas_w)))
        gy = max(0, min(gy, max(0, self.h - canvas_h)))
        header = f"GW{gx},{gy},{width_bytes},{canvas_h},".encode("ascii")
        self.cmds.append(header + mono.tobytes() + b"\n")
        return min(tw, canvas_w)

    def _pick_epl_font(self, raw, box_w, box_h, pref_scale=1.0, bold_hint=True):
        """Pick the largest built-in EPL2 font (id, h_mult, v_mult) fitting inside box_w × box_h."""
        n_chars = max(1, len(raw))
        max_h = max(12, int((box_h - 4) * pref_scale))
        max_w = max(16, int(box_w - 6))

        candidates = [
            (4, 2, 2), (3, 2, 2), (4, 2, 1), (3, 2, 1),
            (4, 1, 1), (3, 1, 1), (2, 1, 1), (1, 1, 1),
        ]
        if not bold_hint:
            candidates = [(3, 1, 1), (2, 1, 1), (1, 1, 1)]

        for fid, hm, vm in candidates:
            pitch, ch_h = _EPL_FONTS[fid]
            if ch_h * vm <= max_h and (n_chars * pitch * hm) <= max_w:
                return fid, hm, vm
        return 1, 1, 1

    def text_in_box(self, text, x_left, x_right, y_top, y_bottom, pref_scale=0.82,
                    bold_hint=True, strikethrough=False):
        raw = " ".join((text or "").split())
        if not raw:
            return
        box_w = max(16, int(x_right - x_left))
        box_h = max(12, int(y_bottom - y_top))

        if not raw.isascii():
            px = max(11, int(box_h * pref_scale * 0.85))
            drawn_w = self._draw_bitmap_text(raw, x_left, x_right, y_top, y_bottom, px_size=px, bold=bold_hint)
            if strikethrough and drawn_w:
                sx = int(x_left + max(0, (box_w - drawn_w) // 2))
                sh = 3 if self.h >= 300 else 2
                sy = int((y_top + y_bottom) // 2 - sh // 2)
                self.line(sx, sy, drawn_w, sh)
            return

        fid, hm, vm = self._pick_epl_font(raw, box_w, box_h, pref_scale=pref_scale, bold_hint=bold_hint)
        pitch, char_h = _EPL_FONTS[fid]
        eff_pitch = pitch * hm
        max_chars = max(1, (box_w - 6) // eff_pitch)
        if len(raw) > max_chars:
            raw = raw[:max_chars]

        text_w = len(raw) * eff_pitch
        text_h = char_h * vm
        x = int(x_left + max(2, (box_w - text_w) // 2))
        y = int(y_top + max(1, (box_h - text_h) // 2))
        cmd = f'A{x},{y},0,{fid},{hm},{vm},N,"{self._esc(raw)}"\n'
        self.cmds.append(cmd.encode("ascii"))

        if strikethrough:
            strike_h = 3 if self.h >= 300 else 2
            strike_y = int(y + text_h // 2 - strike_h // 2)
            self.line(max(int(x_left) + 2, x - 3), strike_y, min(box_w - 4, text_w + 6), strike_h)

    def wrapped_text(self, text, x_left, x_right, y_top, y_bottom, max_lines=2):
        raw = " ".join((text or "").split())
        if not raw:
            return
        box_w = max(16, int(x_right - x_left))
        box_h = max(16, int(y_bottom - y_top))

        if not raw.isascii():
            font_path = _find_ttf_font(bold=True)
            max_w = max(16, box_w - 8)
            single_px = max(11, int(box_h * 0.58))
            if Image and font_path:
                rt1, dir1 = _prepare_pillow_text(raw, font_path)
                f1 = ImageFont.truetype(font_path, single_px)
                _, _, tw1, th1 = _measure_text(f1, rt1, direction=dir1)
                if tw1 <= max_w and th1 <= box_h - 4:
                    self._draw_bitmap_text(raw, x_left, x_right, y_top, y_bottom, px_size=single_px, bold=True)
                    return

                # Find largest font size that fits cleanly in <= max_lines
                line_h = box_h / float(max_lines)
                px = max(10, int(line_h * 0.82))
                lines = []
                while px >= 10:
                    f_try = ImageFont.truetype(font_path, px)
                    est_chars = max(6, int(max_w / max(px * 0.54, 1.0)))
                    cand = textwrap.wrap(raw, width=est_chars, break_long_words=True)
                    if len(cand) <= max_lines:
                        fits_all = True
                        for ln in cand:
                            rt_l, dir_l = _prepare_pillow_text(ln, font_path)
                            _, _, tw_l, _ = _measure_text(f_try, rt_l, direction=dir_l)
                            if tw_l > max_w:
                                fits_all = False
                                break
                        if fits_all:
                            lines = cand
                            break
                    px -= 1
                if not lines:
                    px = 10
                    est_chars = max(6, int(max_w / 5.5))
                    all_lines = textwrap.wrap(raw, width=est_chars, break_long_words=True)
                    lines = all_lines[:max_lines]
                    if len(all_lines) > max_lines and lines:
                        lines[-1] = lines[-1].rstrip() + "…"
            else:
                line_h = box_h / float(max_lines)
                px = max(10, int(line_h * 0.80))
                est_chars = max(8, int((box_w - 8) / (px * 0.56)))
                lines = textwrap.wrap(raw, width=est_chars)[:max_lines]

            seg_h = box_h / float(max(1, len(lines)))
            for idx, ln in enumerate(lines):
                ly1 = y_top + idx * seg_h
                ly2 = ly1 + seg_h
                self._draw_bitmap_text(ln, x_left, x_right, ly1, ly2, px_size=px, bold=True)
            return

        # ASCII: pick largest font that fits in 1 or 2 lines
        for fid in (4, 3, 2, 1):
            pitch, ch_h = _EPL_FONTS[fid]
            max_chars = max(6, (box_w - 8) // pitch)
            lines = textwrap.wrap(raw, width=max_chars)
            if len(lines) <= max_lines and (len(lines) * (ch_h + 2)) <= box_h:
                seg_h = box_h / float(max(1, len(lines)))
                for idx, ln in enumerate(lines):
                    ly1 = y_top + idx * seg_h
                    ly2 = ly1 + seg_h
                    tw = len(ln) * pitch
                    x = int(x_left + max(2, (box_w - tw) // 2))
                    y = int(ly1 + max(1, (seg_h - ch_h) // 2))
                    self.cmds.append(f'A{x},{y},0,{fid},1,1,N,"{self._esc(ln)}"\n'.encode("ascii"))
                return

        # Fallback: font 1 truncated to max_lines
        pitch, ch_h = _EPL_FONTS[1]
        max_chars = max(6, (box_w - 8) // pitch)
        lines = textwrap.wrap(raw, width=max_chars)[:max_lines]
        seg_h = box_h / float(max(1, len(lines)))
        for idx, ln in enumerate(lines):
            ly1 = y_top + idx * seg_h
            tw = len(ln) * pitch
            x = int(x_left + max(2, (box_w - tw) // 2))
            y = int(ly1 + max(0, (seg_h - ch_h) // 2))
            self.cmds.append(f'A{x},{y},0,1,1,1,N,"{self._esc(ln)}"\n'.encode("ascii"))

    def barcode_code128(self, value, x_left, x_right, y_top, y_bottom):
        code = (value or "").strip()
        if not code:
            self.text_in_box("No barcode", x_left, x_right, y_top, y_bottom, pref_scale=0.6, bold_hint=False)
            return

        box_w = max(40, int(x_right - x_left))
        bc_h = max(24, int(y_bottom - y_top))
        quiet_zone = max(10, int(box_w * 0.04))
        avail_w = max(32, box_w - 2 * quiet_zone)

        if code.isdigit() and len(code) >= 4:
            modules = 11 * math.ceil(len(code) / 2.0) + 35
        else:
            modules = 11 * len(code) + 35

        max_narrow = max(2, min(6, int(round(self.w / 180.0))))
        narrow = 1
        for cand in range(max_narrow, 0, -1):
            if modules * cand <= avail_w:
                narrow = cand
                break

        bc_w = modules * narrow
        x = int(x_left + max(quiet_zone // 2, (box_w - bc_w) // 2))
        wide = narrow * 2
        cmd = f'B{x},{int(y_top)},0,1,{narrow},{wide},{bc_h},N,"{self._esc(code)}"\n'
        self.cmds.append(cmd.encode("ascii"))

    def build(self, copies=1):
        cnt = max(1, min(999, int(copies or 1)))
        self.cmds.append(f"P{cnt}\n".encode("ascii"))
        return b"".join(self.cmds)


# ---------------------------------------------------------------------------
# Proportional Dynamic EPL2 Layouts (Any Size: 10x5, 5x2.5, 4x2, Custom)
# ---------------------------------------------------------------------------
def _render_product_label(width_mm, height_mm, gap_mm, dpi, speed, darkness,
                          company_name, barcode, product_name, printed_on,
                          show_price=False, old_price=None, final_price=None, copies=1):
    b = EPLLabelBuilder(width_mm, height_mm, gap_mm=gap_mm, dpi=dpi, speed=speed, darkness=darkness)
    pad_x = max(6, int(round(b.w * 0.02)))
    pad_y = max(4, int(round(b.h * 0.03)))
    stroke = 1 if min(b.w, b.h) < 240 else 2

    x1, x2 = pad_x, b.w - pad_x
    yt, yb = pad_y, b.h - pad_y
    inner_h = yb - yt
    inner_w = x2 - x1

    b.box(x1, yt, stroke, x2, yb)

    if show_price:
        y1 = int(yt + inner_h * 0.16)
        y2 = int(yt + inner_h * 0.56)
        y3 = int(yt + inner_h * 0.72)
        y4 = int(yt + inner_h * 0.89)

        b.text_in_box(company_name, x1 + 4, x2 - 4, yt + 2, y1 - 1, pref_scale=0.86, bold_hint=True)
        b.line(x1, y1, inner_w, stroke)

        # Barcode + Digits underneath
        digits_h = max(14, int((y2 - y1) * 0.24))
        bc_top = y1 + max(3, int(inner_h * 0.02))
        bc_bot = y2 - digits_h - max(2, int(inner_h * 0.01))
        b.barcode_code128(barcode, x1 + 4, x2 - 4, bc_top, bc_bot)
        b.text_in_box(barcode, x1 + 4, x2 - 4, bc_bot + 1, y2 - 1, pref_scale=0.82, bold_hint=False)
        b.line(x1, y2, inner_w, stroke)

        # Price Row (RTL order: final price left, old struck price right)
        if old_price is not None and final_price is not None and old_price > final_price:
            mid_x = (x1 + x2) // 2
            b.line(mid_x, y2, stroke, y3 - y2)
            b.text_in_box(f"{final_price:,.2f}", x1 + 4, mid_x - 2, y2 + 2, y3 - 1, pref_scale=0.86, bold_hint=True)
            b.text_in_box(f"{old_price:,.2f}", mid_x + 2, x2 - 4, y2 + 2, y3 - 1, pref_scale=0.78, bold_hint=False, strikethrough=True)
        elif final_price is not None:
            b.text_in_box(f"{final_price:,.2f}", x1 + 4, x2 - 4, y2 + 2, y3 - 1, pref_scale=0.88, bold_hint=True)
        b.line(x1, y3, inner_w, stroke)

        b.wrapped_text(product_name, x1 + 4, x2 - 4, y3 + 2, y4 - 1, max_lines=2)
        b.line(x1, y4, inner_w, stroke)

        ts_txt = printed_on if b.w_mm < 65.0 else f"Printed on: {printed_on}"
        b.text_in_box(ts_txt, x1 + 4, x2 - 4, y4 + 1, yb - 1, pref_scale=0.76, bold_hint=False)
    else:
        y1 = int(yt + inner_h * 0.17)
        y2 = int(yt + inner_h * 0.64)
        y3 = int(yt + inner_h * 0.88)

        b.text_in_box(company_name, x1 + 4, x2 - 4, yt + 2, y1 - 1, pref_scale=0.88, bold_hint=True)
        b.line(x1, y1, inner_w, stroke)

        digits_h = max(14, int((y2 - y1) * 0.22))
        bc_top = y1 + max(4, int(inner_h * 0.025))
        bc_bot = y2 - digits_h - max(2, int(inner_h * 0.01))
        b.barcode_code128(barcode, x1 + 4, x2 - 4, bc_top, bc_bot)
        b.text_in_box(barcode, x1 + 4, x2 - 4, bc_bot + 1, y2 - 1, pref_scale=0.82, bold_hint=False)
        b.line(x1, y2, inner_w, stroke)

        b.wrapped_text(product_name, x1 + 4, x2 - 4, y2 + 2, y3 - 1, max_lines=2)
        b.line(x1, y3, inner_w, stroke)

        ts_txt = printed_on if b.w_mm < 65.0 else f"Printed on: {printed_on}"
        b.text_in_box(ts_txt, x1 + 4, x2 - 4, y3 + 1, yb - 1, pref_scale=0.78, bold_hint=False)

    return b.build(copies=copies)


def _render_lot_label(width_mm, height_mm, gap_mm, dpi, speed, darkness,
                      company_name, lot_code, product_name, footer_text,
                      qty_label=None, show_price=False, old_price=None, final_price=None, copies=1):
    b = EPLLabelBuilder(width_mm, height_mm, gap_mm=gap_mm, dpi=dpi, speed=speed, darkness=darkness)
    pad_x = max(6, int(round(b.w * 0.02)))
    pad_y = max(4, int(round(b.h * 0.03)))
    stroke = 1 if min(b.w, b.h) < 240 else 2

    x1, x2 = pad_x, b.w - pad_x
    yt, yb = pad_y, b.h - pad_y
    inner_h = yb - yt
    inner_w = x2 - x1

    b.box(x1, yt, stroke, x2, yb)

    if show_price:
        y1 = int(yt + inner_h * 0.15)
        y2 = int(yt + inner_h * 0.54)
        y3 = int(yt + inner_h * 0.72)
        y4 = int(yt + inner_h * 0.88)

        b.text_in_box(company_name, x1 + 4, x2 - 4, yt + 2, y1 - 1, pref_scale=0.86, bold_hint=True)
        b.line(x1, y1, inner_w, stroke)

        bc_x1, bc_x2 = x1 + 4, x2 - 4
        if qty_label:
            split_x = int(x1 + inner_w * 0.80)
            b.text_in_box(qty_label, split_x + 2, x2 - 4, y1 + 2, y2 - 2, pref_scale=0.75, bold_hint=True)
            bc_x2 = split_x - 2

        digits_h = max(14, int((y2 - y1) * 0.24))
        bc_top = y1 + max(3, int(inner_h * 0.02))
        bc_bot = y2 - digits_h - max(2, int(inner_h * 0.01))
        b.barcode_code128(lot_code, bc_x1, bc_x2, bc_top, bc_bot)
        b.text_in_box(lot_code, bc_x1, bc_x2, bc_bot + 1, y2 - 1, pref_scale=0.80, bold_hint=False)
        b.line(x1, y2, inner_w, stroke)

        b.wrapped_text(product_name, x1 + 4, x2 - 4, y2 + 2, y3 - 1, max_lines=2)
        b.line(x1, y3, inner_w, stroke)

        if old_price is not None and final_price is not None and old_price > final_price:
            mid_x = (x1 + x2) // 2
            b.line(mid_x, y3, stroke, y4 - y3)
            b.text_in_box(f"{final_price:,.2f}", x1 + 4, mid_x - 2, y3 + 2, y4 - 1, pref_scale=0.86, bold_hint=True)
            b.text_in_box(f"{old_price:,.2f}", mid_x + 2, x2 - 4, y3 + 2, y4 - 1, pref_scale=0.78, bold_hint=False, strikethrough=True)
        elif final_price is not None:
            b.text_in_box(f"{final_price:,.2f}", x1 + 4, x2 - 4, y3 + 2, y4 - 1, pref_scale=0.88, bold_hint=True)
        b.line(x1, y4, inner_w, stroke)

        b.text_in_box(footer_text, x1 + 4, x2 - 4, y4 + 1, yb - 1, pref_scale=0.78, bold_hint=False)
    else:
        y1 = int(yt + inner_h * 0.16)
        y2 = int(yt + inner_h * 0.62)
        y3 = int(yt + inner_h * 0.86)

        b.text_in_box(company_name, x1 + 4, x2 - 4, yt + 2, y1 - 1, pref_scale=0.86, bold_hint=True)
        b.line(x1, y1, inner_w, stroke)

        bc_x1, bc_x2 = x1 + 4, x2 - 4
        if qty_label:
            split_x = int(x1 + inner_w * 0.78)
            b.text_in_box(qty_label, split_x + 2, x2 - 4, y1 + 2, y2 - 2, pref_scale=0.75, bold_hint=True)
            bc_x2 = split_x - 2

        digits_h = max(14, int((y2 - y1) * 0.22))
        bc_top = y1 + max(4, int(inner_h * 0.02))
        bc_bot = y2 - digits_h - max(2, int(inner_h * 0.01))
        b.barcode_code128(lot_code, bc_x1, bc_x2, bc_top, bc_bot)
        b.text_in_box(lot_code, bc_x1, bc_x2, bc_bot + 1, y2 - 1, pref_scale=0.80, bold_hint=False)
        b.line(x1, y2, inner_w, stroke)

        b.wrapped_text(product_name, x1 + 4, x2 - 4, y2 + 2, y3 - 1, max_lines=2)
        b.line(x1, y3, inner_w, stroke)

        b.text_in_box(footer_text, x1 + 4, x2 - 4, y3 + 1, yb - 1, pref_scale=0.78, bold_hint=False)

    return b.build(copies=copies)



def _format_currency_text(amount, currency):
    val_str = "{:,.2f}".format(round(float(amount or 0.0), 2))
    if not currency:
        return val_str
    sym = (currency.symbol or "").strip()
    if not sym:
        return val_str
    if getattr(currency, "position", "after") == "before":
        return f"{sym} {val_str}"
    return f"{val_str} {sym}"


def _carpet_attr_text(product):
    if product.product_template_attribute_value_ids:
        return " ".join(val.name for val in product.product_template_attribute_value_ids if val.name)
    return product.uom_id.name if product.uom_id else ""


def _render_carpet_label(width_mm, height_mm, gap_mm, dpi, speed, darkness,
                         product_name, attr_text, old_price_text, discount_text,
                         final_price_text, copies=1):
    """
    Render the 5-row Carpet Label (matching acc_enhance.report_simple_label_mall)
    as a pure 1-bit EPL2 GW bitmap on whichever defined label size is selected.
    When label stock is horizontal (w >= h, e.g. 10x5 or 5x2.5 cm), rotates 90 deg CCW
    (identical to CSS rotate(270deg)). Strictly clamped to 1 label (never feeds 2nd label).
    """
    b = EPLLabelBuilder(width_mm, height_mm, gap_mm=gap_mm, dpi=dpi, speed=speed, darkness=darkness)
    if not Image:
        return b.build(copies=copies)

    rotate_ccw = (b.w >= b.h)
    card_w = b.h if rotate_ccw else b.w
    card_h = b.w if rotate_ccw else b.h

    img = Image.new("L", (card_w, card_h), 255)
    draw = ImageDraw.Draw(img)

    font_path = _find_ttf_font(bold=True)
    pad_x = max(6, int(round(card_w * 0.03)))
    pad_y = max(6, int(round(card_h * 0.025)))
    x1, x2 = pad_x, card_w - pad_x
    inner_w = max(24, x2 - x1)
    inner_h = max(40, card_h - 2 * pad_y)
    line_thick = 2 if min(card_w, card_h) < 260 else 3

    # 5 rows matching report_simple_label_mall:
    # 1: Name (25%), 2: Attributes/UoM (20%), 3: Old Price (18%), 4: Discount % (15%), 5: Net Price (22%)
    weights = [0.25, 0.20, 0.18, 0.15, 0.22]
    rows_spec = [
        (product_name or "", 2, 0.44),
        (attr_text or "", 2, 0.44),
        (old_price_text or "", 1, 0.56),
        (discount_text or "", 1, 0.58),
        (final_price_text or "", 1, 0.62),
    ]

    def draw_fitted_lines(text, y_top, y_bot, max_lines, scale_hint):
        raw = " ".join((text or "").split())
        if not raw:
            return
        box_h = max(14, int(y_bot - y_top - 4))
        max_w = max(16, inner_w - 6)

        px = max(11, int(round(box_h * scale_hint)))
        if max_lines == 1:
            rt, direction = _prepare_pillow_text(raw, font_path)
            font = ImageFont.truetype(font_path, px) if font_path else ImageFont.load_default()
            while px > 10 and font_path:
                _, _, tw, th = _measure_text(font, rt, direction=direction)
                if tw <= max_w and th <= box_h:
                    break
                px -= 1
                font = ImageFont.truetype(font_path, px)
            bx0, by0, tw, th = _measure_text(font, rt, direction=direction)
            dx = x1 + max(0, (inner_w - tw) // 2) - bx0
            dy = int(y_top + max(0, (y_bot - y_top - th) // 2)) - by0
            _draw_pillow_text(draw, (dx, dy), rt, font=font, fill=0, direction=direction)
            return

        rt_one, dir_one = _prepare_pillow_text(raw, font_path)
        f_one = ImageFont.truetype(font_path, px) if font_path else ImageFont.load_default()
        _, _, tw_one, th_one = _measure_text(f_one, rt_one, direction=dir_one)
        if tw_one <= max_w and th_one <= box_h:
            bx0, by0, tw, th = _measure_text(f_one, rt_one, direction=dir_one)
            dx = x1 + max(0, (inner_w - tw) // 2) - bx0
            dy = int(y_top + max(0, (y_bot - y_top - th) // 2)) - by0
            _draw_pillow_text(draw, (dx, dy), rt_one, font=f_one, fill=0, direction=dir_one)
            return

        px = max(10, int(round((box_h / float(max_lines)) * 0.78)))
        lines = []
        while px >= 10:
            font = ImageFont.truetype(font_path, px) if font_path else ImageFont.load_default()
            est_chars = max(5, int(max_w / max(px * 0.55, 1.0)))
            cand = textwrap.wrap(raw, width=est_chars, break_long_words=True)
            if len(cand) <= max_lines:
                ok = True
                for ln in cand:
                    rt_l, dir_l = _prepare_pillow_text(ln, font_path)
                    _, _, tw_l, _ = _measure_text(font, rt_l, direction=dir_l)
                    if tw_l > max_w:
                        ok = False
                        break
                if ok:
                    lines = cand
                    break
            px -= 1

        if not lines:
            px = 10
            font = ImageFont.truetype(font_path, px) if font_path else ImageFont.load_default()
            est_chars = max(5, int(max_w / 5.8))
            all_l = textwrap.wrap(raw, width=est_chars, break_long_words=True)
            lines = all_l[:max_lines]
            if len(all_l) > max_lines and lines:
                lines[-1] = lines[-1].rstrip() + "…"
        else:
            font = ImageFont.truetype(font_path, px) if font_path else ImageFont.load_default()

        seg_h = (y_bot - y_top) / float(max(1, len(lines)))
        for idx, ln in enumerate(lines):
            rt_l, dir_l = _prepare_pillow_text(ln, font_path)
            bx0, by0, tw, th = _measure_text(font, rt_l, direction=dir_l)
            if tw > max_w and len(ln) > 4:
                trimmed = ln
                while len(trimmed) > 3:
                    trimmed = trimmed[:-1].rstrip()
                    rt_t, dir_t = _prepare_pillow_text(trimmed + "…", font_path)
                    bx0, by0, tw, th = _measure_text(font, rt_t, direction=dir_t)
                    if tw <= max_w:
                        rt_l, dir_l = rt_t, dir_t
                        break
            ly1 = y_top + idx * seg_h
            dx = x1 + max(0, (inner_w - tw) // 2) - bx0
            dy = int(ly1 + max(0, (seg_h - th) // 2)) - by0
            _draw_pillow_text(draw, (dx, dy), rt_l, font=font, fill=0, direction=dir_l)

    cur_y = float(pad_y)
    for idx, (txt, ml, sh) in enumerate(rows_spec):
        row_h = inner_h * weights[idx]
        next_y = cur_y + row_h
        draw_fitted_lines(txt, cur_y, next_y - (line_thick if idx < 4 else 0), ml, sh)
        if idx < 4:
            ly = int(round(next_y - line_thick))
            draw.rectangle([x1, ly, x2, ly + line_thick - 1], fill=0)
        cur_y = next_y

    out_img = img.transpose(getattr(Image, "Transpose", Image).ROTATE_90) if rotate_ccw else img

    # Fit strictly inside (b.w, b.h) with multiple-of-8 dot width so Zebra never feeds an extra blank label
    ow, oh = out_img.size
    target_w = (min(ow, b.w) // 8) * 8
    target_h = min(oh, b.h)
    if ow != target_w or oh != target_h:
        out_img = out_img.crop((0, 0, target_w, target_h))
        ow, oh = target_w, target_h

    mono = out_img.point(lambda p: 0 if p < 185 else 255, "1")
    width_bytes = ow // 8
    header = f"GW0,0,{width_bytes},{oh},".encode("ascii")
    b.cmds.append(header + mono.tobytes() + b"\n")
    return b.build(copies=copies)


def _company_footer(company):
    parts = [p for p in [company.city, company.street, company.website, company.phone] if p]
    return " - ".join(parts)


def _variant_display_name(product):
    if product.product_tmpl_id.attribute_line_ids and product.product_template_attribute_value_ids:
        attrs = " - ".join(val.name for val in product.product_template_attribute_value_ids)
        return f"{product.product_tmpl_id.name} - {attrs}"
    return product.product_tmpl_id.name


def _resolve_label_size(env, size_id=None, width_mm=None, height_mm=None, gap_mm=None, dpi=None):
    if size_id and str(size_id).isdigit():
        rec = env["barcode.label.size"].sudo().browse(int(size_id))
        if rec.exists():
            return (
                float(rec.width_mm),
                float(rec.height_mm),
                float(rec.gap_mm if rec.gap_mm is not None else 3.0),
                int(rec.dpi or 203),
            )
    if width_mm is not None and height_mm is not None:
        try:
            return (
                max(15.0, min(300.0, float(width_mm))),
                max(10.0, min(300.0, float(height_mm))),
                max(0.0, min(20.0, float(gap_mm if gap_mm is not None else 3.0))),
                max(72, min(600, int(dpi or 203))),
            )
        except (TypeError, ValueError):
            pass

    first = env["barcode.label.size"].sudo().search([], order="sequence, id", limit=1)
    if first:
        return (
            float(first.width_mm),
            float(first.height_mm),
            float(first.gap_mm if first.gap_mm is not None else 3.0),
            int(first.dpi or 203),
        )
    return 100.0, 50.0, 3.0, 203


def _item_copies(item_key, default_copies, per_item_copies):
    if isinstance(per_item_copies, dict):
        val = per_item_copies.get(str(item_key))
        if val is None:
            val = per_item_copies.get(item_key)
        if val is not None:
            try:
                return max(0, min(999, int(val)))
            except (TypeError, ValueError):
                pass
    try:
        return max(1, min(999, int(default_copies or 1)))
    except (TypeError, ValueError):
        return 1


class ZebraBarcodeController(http.Controller):

    # -----------------------------------------------------------------------
    # 1. QZ Tray RSA-2048 SHA-512 Signing & override.crt Download
    # -----------------------------------------------------------------------
    @http.route("/acc_enhance/qz/certificate", type="http", auth="user", methods=["GET"])
    def get_qz_certificate(self):
        cert_pem, _ = _get_or_create_qz_keypair(request.env)
        return request.make_response(
            cert_pem,
            headers=[
                ("Content-Type", "text/plain; charset=utf-8"),
                ("Cache-Control", "no-store"),
            ],
        )

    @http.route("/acc_enhance/qz/override.crt", type="http", auth="user", methods=["GET"])
    def download_qz_override_cert(self):
        cert_pem, _ = _get_or_create_qz_keypair(request.env)
        return request.make_response(
            cert_pem,
            headers=[
                ("Content-Type", "application/x-x509-ca-cert"),
                ("Content-Disposition", 'attachment; filename="override.crt"'),
                ("Cache-Control", "no-store"),
            ],
        )

    @http.route("/acc_enhance/qz/sign", type="json", auth="user")
    def sign_qz_request(self, to_sign=""):
        _, key_pem = _get_or_create_qz_keypair(request.env)
        return {"signature": _sign_qz_message_sha512(key_pem, to_sign)}

    # -----------------------------------------------------------------------
    # 2. Dynamic Barcode Label Size CRUD (10x5, 5x2.5 + User-Defined Sizes)
    # -----------------------------------------------------------------------
    @http.route("/acc_enhance/barcode_sizes", type="json", auth="user")
    def list_barcode_sizes(self):
        records = request.env["barcode.label.size"].search([], order="sequence, id")
        return {"sizes": [r.to_dict() for r in records]}

    @http.route("/acc_enhance/barcode_sizes/save", type="json", auth="user")
    def save_barcode_size(self, size_id=None, name="", width_mm=100.0, height_mm=50.0, gap_mm=3.0, dpi=203):
        try:
            w = round(float(width_mm), 2)
            h = round(float(height_mm), 2)
            g = round(float(gap_mm if gap_mm is not None else 3.0), 2)
            d = int(dpi or 203)
        except (TypeError, ValueError):
            return {"error": _("Width, height, gap, and DPI must be valid numbers.")}

        if w < 15.0 or w > 300.0:
            return {"error": _("Width must be between 15 mm and 300 mm.")}
        if h < 10.0 or h > 300.0:
            return {"error": _("Height must be between 10 mm and 300 mm.")}
        if g < 0.0 or g > 20.0:
            return {"error": _("Gap must be between 0 mm and 20 mm.")}
        if d < 72 or d > 600:
            return {"error": _("Printer DPI must be between 72 and 600.")}

        clean_name = (name or "").strip()
        if not clean_name:
            if abs((w * 2) % 10) < 0.01 and abs((h * 2) % 10) < 0.01:
                clean_name = f"{'%g' % (w / 10.0)} cm × {'%g' % (h / 10.0)} cm"
            else:
                clean_name = f"{'%g' % w} × {'%g' % h} mm"

        SizeModel = request.env["barcode.label.size"]
        vals = {"name": clean_name, "width_mm": w, "height_mm": h, "gap_mm": g, "dpi": d}
        if size_id:
            rec = SizeModel.browse(int(size_id))
            if not rec.exists():
                return {"error": _("Selected size no longer exists.")}
            rec.write(vals)
        else:
            last = SizeModel.search([], order="sequence desc, id desc", limit=1)
            vals["sequence"] = (last.sequence + 10) if last else 10
            rec = SizeModel.create(vals)

        records = SizeModel.search([], order="sequence, id")
        return {"size": rec.to_dict(), "sizes": [r.to_dict() for r in records]}

    @http.route("/acc_enhance/barcode_sizes/delete", type="json", auth="user")
    def delete_barcode_size(self, size_id):
        SizeModel = request.env["barcode.label.size"]
        all_recs = SizeModel.search([], order="sequence, id")
        if len(all_recs) <= 1:
            return {"error": _("At least one barcode label size must remain.")}
        rec = SizeModel.browse(int(size_id))
        if rec.exists():
            rec.unlink()
        remaining = SizeModel.search([], order="sequence, id")
        return {"sizes": [r.to_dict() for r in remaining]}

    # -----------------------------------------------------------------------
    # 3. Preview Selected Items for the Multi-Copy Print Dialog
    # -----------------------------------------------------------------------
    @http.route("/acc_enhance/zebra_epl/preview_items", type="json", auth="user")
    def preview_zebra_items(self, report_name, doc_ids):
        env = request.env
        items = []
        if report_name in (
            "acc_enhance.zebra_epl_pt_price_ad",
            "acc_enhance.zebra_epl_pt_price",
            "acc_enhance.zebra_epl_pt_noprice",
        ):
            for p in env["product.template"].browse(doc_ids):
                items.append({"key": str(p.id), "name": p.display_name or "", "code": p.barcode or ""})
        elif report_name in (
            "acc_enhance.zebra_epl_pp_price_ad",
            "acc_enhance.zebra_epl_pp_price",
            "acc_enhance.zebra_epl_pp_noprice",
            "acc_enhance.zebra_epl_carpet_label",
        ):
            for p in env["product.product"].browse(doc_ids):
                items.append({"key": str(p.id), "name": _variant_display_name(p), "code": p.barcode or ""})
        elif report_name in ("acc_enhance.zebra_epl_picking_lots", "acc_enhance.zebra_epl_move_line_lots"):
            mls = (
                env["stock.picking"].browse(doc_ids).mapped("move_line_ids")
                if report_name == "acc_enhance.zebra_epl_picking_lots"
                else env["stock.move.line"].browse(doc_ids)
            )
            for ml in mls:
                code = ml.lot_name or (ml.lot_id.name if ml.lot_id else "")
                items.append({"key": str(ml.id), "name": ml.product_id.name or "", "code": code})
        elif report_name == "acc_enhance.zebra_epl_lot_price":
            for lot in env["stock.lot"].browse(doc_ids):
                items.append({"key": str(lot.id), "name": lot.product_id.name or "", "code": lot.name or ""})
        return {"items": items}

    # -----------------------------------------------------------------------
    # 4. Generate Raw EPL2 Payload (Dynamic Size + Multi-Copy)
    # -----------------------------------------------------------------------
    @http.route("/acc_enhance/zebra_epl", type="json", auth="user")
    def generate_zebra_epl(self, report_name, doc_ids=None, size_id=None,
                           width_mm=None, height_mm=None, gap_mm=None, dpi=None,
                           speed=2, darkness=13, copies=1, per_item_copies=None):
        env = request.env
        company = env.company
        doc_ids = doc_ids or []
        w_mm, h_mm, g_mm, target_dpi = _resolve_label_size(
            env, size_id=size_id, width_mm=width_mm, height_mm=height_mm, gap_mm=gap_mm, dpi=dpi
        )
        now_local = fields.Datetime.context_timestamp(env.user, datetime.datetime.now())
        ts_fmt = "%Y-%m-%d %I:%M %p" if w_mm < 65.0 else "%Y-%m-%d %I:%M:%S %p"
        printed_on = now_local.strftime(ts_fmt)

        payloads = []
        total_printed = 0

        if report_name == "acc_enhance.zebra_epl_test":
            c_cnt = _item_copies("test", copies, per_item_copies)
            if c_cnt > 0:
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company_name=company.name or "بنزايون عرفة",
                    barcode="9900000848",
                    product_name="سجاد كهرمان - Striped Duvet 3 Pcs",
                    printed_on=printed_on,
                    show_price=True,
                    old_price=4381.11,
                    final_price=3504.89,
                    copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_pt_price_ad":
            for prod in env["product.template"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                list_p = float(prod.list_price or 0.0)
                disc_p = float(getattr(prod, "price_after_discount", list_p) or 0.0)
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company.name or "", prod.barcode or "", prod.display_name or "",
                    printed_on, show_price=True,
                    old_price=list_p if list_p > disc_p else None,
                    final_price=disc_p, copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_pt_price":
            for prod in env["product.template"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company.name or "", prod.barcode or "", prod.display_name or "",
                    printed_on, show_price=True,
                    old_price=None, final_price=float(prod.list_price or 0.0), copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_pt_noprice":
            for prod in env["product.template"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company.name or "", prod.barcode or "", prod.display_name or "",
                    printed_on, show_price=False, copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_pp_price_ad":
            for prod in env["product.product"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                list_p = float(prod.list_price or 0.0)
                disc_p = float(getattr(prod, "price_after_discount", list_p) or 0.0)
                qf = float(getattr(prod, "qf_value", 1.0) or 1.0)
                unit_p = float(getattr(prod, "unit_price", disc_p) or 0.0)
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company.name or "", prod.barcode or "", _variant_display_name(prod),
                    printed_on, show_price=True,
                    old_price=(list_p * qf) if list_p > disc_p else None,
                    final_price=unit_p, copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_pp_price":
            for prod in env["product.product"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                unit_bd = float(getattr(prod, "unit_price_bd", prod.lst_price) or 0.0)
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company.name or "", prod.barcode or "", _variant_display_name(prod),
                    printed_on, show_price=True,
                    old_price=None, final_price=unit_bd, copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_pp_noprice":
            for prod in env["product.product"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                payloads.append(_render_product_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    company.name or "", prod.barcode or "", _variant_display_name(prod),
                    printed_on, show_price=False, copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name in ("acc_enhance.zebra_epl_picking_lots", "acc_enhance.zebra_epl_move_line_lots"):
            move_lines = (
                env["stock.picking"].browse(doc_ids).mapped("move_line_ids")
                if report_name == "acc_enhance.zebra_epl_picking_lots"
                else env["stock.move.line"].browse(doc_ids)
            )
            for ml in move_lines:
                c_cnt = _item_copies(ml.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                comp = ml.company_id or company
                qty_lbl = None
                if round(ml.qty_done or 0.0, 1) > 1:
                    qty_lbl = f"{round(ml.qty_done, 1)} {ml.product_uom_id.name}"
                pname = ml.product_id.name
                if ml.product_id.product_template_attribute_value_ids:
                    pname += " - " + " - ".join(a.name for a in ml.product_id.product_template_attribute_value_ids)
                payloads.append(_render_lot_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    comp.name or "", ml.lot_name or (ml.lot_id.name if ml.lot_id else ""),
                    pname, _company_footer(comp), qty_label=qty_lbl, show_price=False, copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_lot_price":
            for lot in env["stock.lot"].browse(doc_ids):
                c_cnt = _item_copies(lot.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                comp = lot.company_id or company
                qty = float(lot.product_qty or 0.0)
                qty_lbl = str(round(qty, 2)).rstrip("0").rstrip(".") if round(qty) > 1 else None
                pname = lot.product_id.name
                if lot.product_id.product_template_attribute_value_ids:
                    pname += " - " + " - ".join(a.name for a in lot.product_id.product_template_attribute_value_ids)
                disc = float(getattr(lot.product_id, "product_discount", 0.0) or 0.0)
                unit_bd = float(getattr(lot.product_id, "unit_price_bd", 0.0) or 0.0)
                unit_final = float(getattr(lot.product_id, "unit_price", 0.0) or 0.0)
                payloads.append(_render_lot_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    comp.name or "", lot.name or "", pname, _company_footer(comp),
                    qty_label=qty_lbl, show_price=True,
                    old_price=(qty * unit_bd) if disc > 0 else None,
                    final_price=(qty * unit_final), copies=c_cnt,
                ))
                total_printed += c_cnt

        elif report_name == "acc_enhance.zebra_epl_carpet_label":
            for prod in env["product.product"].browse(doc_ids):
                c_cnt = _item_copies(prod.id, copies, per_item_copies)
                if c_cnt <= 0:
                    continue
                comp = prod.company_id or company
                curr = comp.currency_id or company.currency_id
                qf = float(getattr(prod, "qf_value", 1.0) or 1.0)
                lst_p = float(prod.lst_price or 0.0)
                disc_pct = round(float(getattr(prod, "product_discount", 0.0) or 0.0), 2)
                unit_p = float(getattr(prod, "unit_price", lst_p) or 0.0)
                payloads.append(_render_carpet_label(
                    w_mm, h_mm, g_mm, target_dpi, speed, darkness,
                    product_name=prod.name or "",
                    attr_text=_carpet_attr_text(prod),
                    old_price_text=_format_currency_text(round(qf * lst_p, 2), curr),
                    discount_text=f"{'%g' % disc_pct} %",
                    final_price_text=_format_currency_text(round(unit_p, 2), curr),
                    copies=c_cnt,
                ))
                total_printed += c_cnt

        combined = b"".join(payloads)
        return {
            "epl_base64": base64.b64encode(combined).decode("ascii"),
            "label_count": total_printed,
            "unique_items": len(payloads),
            "size_text": f"{'%g' % w_mm}×{'%g' % h_mm} mm",
        }
