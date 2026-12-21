from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class BarcodeLabelSize(models.Model):
    _name = "barcode.label.size"
    _description = "Barcode Label Size"
    _order = "sequence, id"

    name = fields.Char(string="Size Name", required=True)
    width_mm = fields.Float(string="Width (mm)", required=True, default=100.0, digits=(10, 2))
    height_mm = fields.Float(string="Height (mm)", required=True, default=50.0, digits=(10, 2))
    gap_mm = fields.Float(string="Label Gap (mm)", required=True, default=3.0, digits=(10, 2))
    dpi = fields.Integer(string="Printer DPI", required=True, default=203)
    sequence = fields.Integer(string="Sequence", default=10)
    active = fields.Boolean(string="Active", default=True)
    short_label = fields.Char(string="Badge", compute="_compute_short_label")

    @api.depends("width_mm", "height_mm")
    def _compute_short_label(self):
        for rec in self:
            w = rec.width_mm or 0.0
            h = rec.height_mm or 0.0
            if w >= 10 and h >= 10 and abs((w * 2) % 10) < 0.01 and abs((h * 2) % 10) < 0.01:
                w_cm = "%g" % (w / 10.0)
                h_cm = "%g" % (h / 10.0)
                rec.short_label = f"{w_cm}×{h_cm}"
            else:
                rec.short_label = f"{'%g' % w}×{'%g' % h}"

    @api.constrains("width_mm", "height_mm", "gap_mm", "dpi")
    def _check_dimensions(self):
        for rec in self:
            if rec.width_mm < 15.0 or rec.width_mm > 300.0:
                raise ValidationError(_("Label width must be between 15 mm and 300 mm."))
            if rec.height_mm < 10.0 or rec.height_mm > 300.0:
                raise ValidationError(_("Label height must be between 10 mm and 300 mm."))
            if rec.gap_mm < 0.0 or rec.gap_mm > 20.0:
                raise ValidationError(_("Label gap must be between 0 mm and 20 mm."))
            if rec.dpi < 72 or rec.dpi > 600:
                raise ValidationError(_("Printer DPI must be between 72 and 600."))

    def to_dict(self):
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "width_mm": round(float(self.width_mm), 2),
            "height_mm": round(float(self.height_mm), 2),
            "gap_mm": round(float(self.gap_mm if self.gap_mm is not None else 3.0), 2),
            "dpi": int(self.dpi or 203),
            "sequence": int(self.sequence or 10),
            "short_label": self.short_label or f"{'%g' % self.width_mm}×{'%g' % self.height_mm}",
        }
