import base64
from odoo import models, fields, api


class ProductImage(models.Model):
    _inherit = 'product.image'

    image_size_str = fields.Char(string="Image Size", compute='_compute_image_size', store=True)
    source_url = fields.Char(
        string="Source Image URL",
        index=True,
        help="Original URL used to import this image automatically (prevents duplicate imports).",
    )
    apply_to_all_variants = fields.Boolean(
        string="Apply to All Variants",
        default=False,
        help="When checked, saving this photo automatically copies it to all other variants of the same product.",
    )

    @api.depends('image_1920')
    def _compute_image_size(self):
        if self.env.context.get('skip_variant_image_sync'):
            return
        for record in self:
            if record.image_1920:
                try:
                    binary_data = base64.b64decode(record.image_1920)
                    size_kb = len(binary_data) / 1024.0
                    if size_kb >= 1024:
                        record.image_size_str = f"{size_kb / 1024.0:.2f} MB"
                    else:
                        record.image_size_str = f"{size_kb:.2f} KB"
                except Exception:
                    record.image_size_str = "0 KB"
            else:
                record.image_size_str = "0 KB"

    def _propagate_to_other_variants(self):
        """Copy this variant photo to every other variant of the same product template using native ORM create."""
        for record in self:
            variant = record.product_variant_id
            if not variant or not variant.product_tmpl_id or not record.image_1920:
                continue

            other_variants = variant.product_tmpl_id.product_variant_ids - variant
            if not other_variants:
                continue

            img_data = record.image_1920
            size_str = record.image_size_str
            vals_to_create = []
            for other in other_variants:
                copy_vals = {
                    'name': record.name,
                    'image_1920': img_data,
                    'sequence': record.sequence,
                    'product_variant_id': other.id,
                    'apply_to_all_variants': False,
                }
                if getattr(record, 'video_url', False):
                    copy_vals['video_url'] = record.video_url
                vals_to_create.append(copy_vals)

            if vals_to_create:
                new_records = self.with_context(skip_variant_image_sync=True).create(vals_to_create)
                if size_str:
                    new_records.with_context(skip_variant_image_sync=True).write({'image_size_str': size_str})

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get('skip_variant_image_sync'):
            to_sync = records.filtered(lambda r: r.apply_to_all_variants and r.product_variant_id)
            if to_sync:
                to_sync._propagate_to_other_variants()
                to_sync.with_context(skip_variant_image_sync=True).write({'apply_to_all_variants': False})
        return records

    def write(self, vals):
        res = super().write(vals)
        if vals.get('apply_to_all_variants') and not self.env.context.get('skip_variant_image_sync'):
            to_sync = self.filtered(lambda r: r.apply_to_all_variants and r.product_variant_id)
            if to_sync:
                to_sync._propagate_to_other_variants()
                to_sync.with_context(skip_variant_image_sync=True).write({'apply_to_all_variants': False})
        return res