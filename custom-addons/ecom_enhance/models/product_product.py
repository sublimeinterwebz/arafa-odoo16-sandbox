import base64
import io
import logging
import re
from urllib.parse import urlparse

import requests
from PIL import Image, ImageOps

from odoo import models, fields, api, _

_logger = logging.getLogger(__name__)

MAX_IMAGE_DOWNLOAD_BYTES = 15 * 1024 * 1024  # 15 MB safety cap
MAX_IMAGE_DIMENSION = 1920
JPEG_QUALITY = 85

# Intentionally omit image/webp and image/avif from Accept so WordPress/CDN servers
# return the original JPEG/PNG instead of auto-converting to WebP.
BROWSER_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'image/jpeg,image/png,image/gif,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}


class ProductProduct(models.Model):
    super_model = 'product.product'
    _inherit = 'product.product'

    website_hidden = fields.Boolean(
        string="Hide on E-commerce",
        default=False,
        help="If checked, this specific variant will not be visible or selectable on the website.",
    )

    variant_image_ids = fields.One2many(
        'product.image',
        'product_variant_id',
        string="Variant Media",
    )

    ecomm_description = fields.Html(
        related='product_tmpl_id.ecomm_description',
        readonly=False,
        string="eCommerce Description",
        help="Custom description displayed on the website product page.",
    )

    ecommerce_price = fields.Float(
        string="Ecommerce Selling Price",
        related="product_tmpl_id.ecommerce_price",
        store=True,
        readonly=False,
    )

    ecommerce_discount = fields.Float(
        string="Ecommerce Discount (%)",
        related="product_tmpl_id.ecommerce_discount",
        store=True,
        readonly=False,
    )

    ecom_price_extra = fields.Float(
        string="eCommerce Variant Extra Price",
        compute="_compute_ecom_price_extra",
        digits='Product Price',
        help="Sum of discount-adjusted eCommerce extra prices across this variant's attribute values.",
    )

    ecom_lst_price = fields.Float(
        string="eCommerce Variant Selling Price",
        compute="_compute_ecom_lst_price",
        digits='Product Price',
        help="Gross eCommerce selling price for this variant (Ecommerce Selling Price + eCommerce Variant Extra Price).",
    )

    @api.depends(
        'product_template_attribute_value_ids.ecom_price_extra',
        'product_template_attribute_value_ids.ptav_active',
    )
    def _compute_ecom_price_extra(self):
        for product in self:
            product.ecom_price_extra = sum(
                product.product_template_attribute_value_ids.mapped('ecom_price_extra')
            )

    @api.depends('ecommerce_price', 'list_price', 'ecom_price_extra')
    def _compute_ecom_lst_price(self):
        for product in self:
            base_ecom = product.ecommerce_price or product.list_price or 0.0
            product.ecom_lst_price = base_ecom + product.ecom_price_extra

    # -------------------------------------------------------------------------
    # Automated Image URL Import Fields
    # -------------------------------------------------------------------------
    image_url = fields.Char(
        string="Main Image URL",
        help="HTTP/HTTPS URL of the main variant image. Updating this queues an automatic download.",
    )
    extra_image_urls = fields.Text(
        string="Extra Gallery Image URLs",
        help="Additional Variant Media image URLs separated by commas, semicolons, or new lines.",
    )
    image_import_overwrite = fields.Boolean(
        string="Overwrite Existing Main Image",
        default=False,
        help="If unchecked, variants that already have a main image will keep it during URL import.",
    )
    image_import_status = fields.Selection(
        [
            ('none', 'None'),
            ('pending', 'Pending Download'),
            ('done', 'Downloaded'),
            ('error', 'Error'),
        ],
        string="Image Import Status",
        default='none',
        index=True,
        copy=False,
    )
    image_import_error = fields.Text(
        string="Image Import Error",
        readonly=True,
        copy=False,
    )

    def _get_images(self):
        """
        Overrides the core image fetcher so Odoo's native controller
        and JS recognize the variant's specific images.
        """
        self.ensure_one()
        images = [self]

        if self.variant_image_ids:
            images += list(self.variant_image_ids)

        return images

    # -------------------------------------------------------------------------
    # ORM Hooks: Auto-queue variants when URLs are imported via CSV/Excel
    # -------------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('skip_image_url_queue'):
            for vals in vals_list:
                has_url = bool((vals.get('image_url') or '').strip() or (vals.get('extra_image_urls') or '').strip())
                if has_url and 'image_import_status' not in vals:
                    vals['image_import_status'] = 'pending'
                    vals['image_import_error'] = False
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get('skip_image_url_queue'):
            url_fields_touched = 'image_url' in vals or 'extra_image_urls' in vals
            if url_fields_touched and 'image_import_status' not in vals:
                res = super().write(vals)
                to_queue = self.filtered(
                    lambda v: bool((v.image_url or '').strip() or (v.extra_image_urls or '').strip())
                )
                if to_queue:
                    to_queue.with_context(skip_image_url_queue=True).write({
                        'image_import_status': 'pending',
                        'image_import_error': False,
                    })
                return res
        return super().write(vals)

    # -------------------------------------------------------------------------
    # Image Download & Compression Helpers
    # -------------------------------------------------------------------------
    @api.model
    def _parse_extra_urls(self, raw_text):
        """Split comma, semicolon, or newline separated URLs into a deduplicated list."""
        if not raw_text:
            return []
        tokens = re.split(r'[\r\n,;]+', raw_text)
        seen = set()
        urls = []
        for token in tokens:
            url = token.strip()
            if url and url not in seen:
                seen.add(url)
                urls.append(url)
        return urls

    @staticmethod
    def _is_raw_webp(raw_bytes):
        """Check WebP RIFF container magic bytes (RIFF....WEBP)."""
        return len(raw_bytes) >= 12 and raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP'

    @api.model
    def _download_and_compress_image(self, url, timeout=15):
        """
        Download an image from a URL, validate it with Pillow, resize to max 1920px,
        compress (JPEG 85% for opaque, optimized PNG for transparent), and return base64 bytes.
        Falls back to raw WebP bytes if the server's Pillow build lacks libwebp support.
        """
        url = (url or '').strip()
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise ValueError(_("Invalid URL format: %s") % url)

        try:
            response = requests.get(
                url,
                headers=BROWSER_HEADERS,
                timeout=timeout,
                stream=True,
                allow_redirects=True,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ValueError(_("HTTP error for %s: %s") % (url, str(exc)))

        chunks = []
        total_size = 0
        for chunk in response.iter_content(chunk_size=65536):
            if chunk:
                total_size += len(chunk)
                if total_size > MAX_IMAGE_DOWNLOAD_BYTES:
                    raise ValueError(_("Image exceeds 15 MB limit: %s") % url)
                chunks.append(chunk)

        raw_bytes = b''.join(chunks)
        if not raw_bytes:
            raise ValueError(_("Empty response from %s") % url)

        try:
            img = Image.open(io.BytesIO(raw_bytes))
            img.load()
            img = ImageOps.exif_transpose(img)
        except Exception as exc:
            # If the server's Pillow lacks libwebp, still accept valid WebP images directly
            if self._is_raw_webp(raw_bytes):
                return base64.b64encode(raw_bytes)
            content_type = response.headers.get('Content-Type', 'unknown')
            raise ValueError(
                _("URL did not return a valid image (%s, Content-Type: %s): %s")
                % (url, content_type, str(exc))
            )

        # Resize proportionally to match ecom_enhance's 1920px standard
        resample = getattr(Image, 'Resampling', Image).LANCZOS
        if max(img.size) > MAX_IMAGE_DIMENSION:
            img.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), resample)

        out_buffer = io.BytesIO()
        has_alpha = (
            img.mode in ('RGBA', 'LA')
            or (img.mode == 'P' and 'transparency' in img.info)
        )
        if has_alpha:
            img.convert('RGBA').save(out_buffer, format='PNG', optimize=True)
        else:
            img.convert('RGB').save(
                out_buffer,
                format='JPEG',
                quality=JPEG_QUALITY,
                optimize=True,
            )

        return base64.b64encode(out_buffer.getvalue())

    def _process_single_variant_image_urls(self, overwrite=None):
        """Download and attach main + gallery images for a single product.product record."""
        self.ensure_one()
        should_overwrite = self.image_import_overwrite if overwrite is None else overwrite
        errors = []
        updated_any = False

        # 1. Main Variant Image (image_1920)
        main_url = (self.image_url or '').strip()
        if main_url:
            if should_overwrite or not self.image_1920:
                try:
                    img_b64 = self._download_and_compress_image(main_url)
                    self.with_context(skip_image_url_queue=True).write({'image_1920': img_b64})
                    updated_any = True
                except Exception as exc:
                    errors.append(f"[Main] {exc}")

        # 2. Extra Variant Gallery Images (variant_image_ids)
        extra_urls = self._parse_extra_urls(self.extra_image_urls)
        if extra_urls:
            existing_urls = set(filter(None, self.variant_image_ids.mapped('source_url')))
            next_seq = max(self.variant_image_ids.mapped('sequence') or [0]) + 10
            ProductImage = self.env['product.image'].with_context(skip_variant_image_sync=True)

            for idx, url in enumerate(extra_urls, start=1):
                if url in existing_urls:
                    continue
                try:
                    img_b64 = self._download_and_compress_image(url)
                    ProductImage.create({
                        'name': f"{self.display_name or self.barcode or 'Variant'} - {idx}",
                        'image_1920': img_b64,
                        'product_variant_id': self.id,
                        'source_url': url,
                        'sequence': next_seq,
                        'apply_to_all_variants': False,
                    })
                    existing_urls.add(url)
                    next_seq += 10
                    updated_any = True
                except Exception as exc:
                    errors.append(f"[Extra #{idx}] {exc}")

        if errors:
            self.with_context(skip_image_url_queue=True).write({
                'image_import_status': 'error',
                'image_import_error': '\n'.join(errors),
            })
            return False, errors

        if main_url or extra_urls:
            self.with_context(skip_image_url_queue=True).write({
                'image_import_status': 'done',
                'image_import_error': False,
            })
        return True, []

    def action_fetch_images_from_urls(self):
        """Manual button / list-view Server Action to download images for selected variants."""
        success_count = 0
        error_count = 0

        for variant in self:
            if not (variant.image_url or '').strip() and not (variant.extra_image_urls or '').strip():
                continue
            ok, _errors = variant._process_single_variant_image_urls(overwrite=True)
            if ok:
                success_count += 1
            else:
                error_count += 1

        if len(self) == 1:
            return True

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Image URL Import Finished'),
                'message': _('%d variant(s) updated, %d failed (filter by Image Import Status = Error to review).')
                % (success_count, error_count),
                'type': 'warning' if error_count else 'success',
                'sticky': bool(error_count),
            },
        }

    @api.model
    def _cron_fetch_pending_variant_images(self, batch_size=30):
        """
        Scheduled Action: Safely processes pending variant image URLs in batches.
        Commits after each variant so progress is never lost on slow external servers.
        """
        pending_variants = self.search(
            [('image_import_status', '=', 'pending')],
            limit=batch_size,
            order='id asc',
        )
        if not pending_variants:
            return

        _logger.info("[ecom_enhance] Processing %d pending variant image URL(s)...", len(pending_variants))
        for variant in pending_variants:
            try:
                variant._process_single_variant_image_urls()
            except Exception as exc:
                _logger.exception("[ecom_enhance] Unexpected error importing image for variant ID %s", variant.id)
                variant.with_context(skip_image_url_queue=True).write({
                    'image_import_status': 'error',
                    'image_import_error': str(exc),
                })
            # Commit per variant outside tests so completed downloads are preserved
            if not getattr(self.env.registry, 'in_test_mode', lambda: False)():
                self.env.cr.commit()