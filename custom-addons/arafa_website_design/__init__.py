from . import models

from .models.product_template import HOME_TAG_NAMES


def post_init_hook(cr, registry):
    """Create the product tags that drive the homepage sections, unless the
    client already has tags with those names."""
    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})
    Tag = env['product.tag']
    for name in HOME_TAG_NAMES.values():
        if not Tag.search([('name', '=ilike', name)], limit=1):
            Tag.create({'name': name})
