from odoo import models, fields

class UserAllowedPricelist(models.Model):
    _name = "user.allowed.pricelist"
    _description = "Allowed Pricelists per User"
    _rec_name = "pricelist_id"

    user_id = fields.Many2one(
        "res.users",
        string="User",
        required=True,
        ondelete="cascade",
        index=True,
    )
    pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Pricelist",
        required=True,
        ondelete="cascade",
        index=True,
    )

    _sql_constraints = [
        (
            "user_pricelist_unique",
            "unique(user_id, pricelist_id)",
            "This pricelist is already allowed for this user."
        )
    ]
    
class ResUsers(models.Model):
    _inherit = "res.users"

    allowed_pricelist_ids = fields.One2many(
        "user.allowed.pricelist",  # the mapping model
        "user_id",                 # the field on mapping model that links back
        string="Allowed Pricelists"
    )

    crm_team_ids = fields.Many2many(
        "crm.team",
        "crm_team_res_users_rel",  # relation table name
        "user_id",
        "team_id",
        string="Sales Teams",
        readonly=True
    )
    
    """
    crm_team_ids = fields.Many2many(
        "crm.team",
        compute="_compute_crm_team_ids",
        string="Sales Teams ",
        store=False,  # non-stored as you requested
    )

    def _compute_crm_team_ids(self):
        Team = self.env['crm.team']
        for user in self:
            if user.id:
                user.crm_team_ids = Team.search([('member_ids', 'in', [user.id])])
            else:
                user.crm_team_ids = Team.browse()
    """