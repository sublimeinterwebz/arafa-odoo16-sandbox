from odoo import models, fields, api,_
from ast import literal_eval
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    journal_item_ids = fields.One2many(
        'account.move.line', 
        compute='_compute_journal_items', 
        string='Journal Items',
        store=False
    )
    origin_cn = fields.Boolean(string='From Credit Note',default=False)
    from_rbill= fields.Boolean(string='From Rbill',default=False)
    is_return_from_credit_note = fields.Boolean(string='Is Return from Credit Note', default=False)

    @api.depends('move_ids')
    def _compute_journal_items(self):
        for picking in self:
            # Get valuation layers related to this picking
            valuation_layers = self.env['stock.valuation.layer'].search([
                ('stock_move_id', 'in', picking.move_ids.ids)
            ])
            # Get related accounting moves from valuation layers
            account_moves = valuation_layers.mapped('account_move_id')
            # Get all journal items from those moves
            journal_items = self.env['account.move.line'].search([
                ('move_id', 'in', account_moves.ids)
            ])
            picking.journal_item_ids = journal_items

    def action_view_stock_valuation_layers2(self):
        self.ensure_one()
        scraps = self.env['stock.scrap'].search([('picking_id', '=', self.id)])
        domain = [('id', 'in', (self.move_ids + scraps.move_id).stock_valuation_layer_ids.ids)]
        # Call the NEW action instead of the old one
        action = self.env["ir.actions.actions"]._for_xml_id("your_module.stock_valuation_layer_action2")
        context = literal_eval(action['context'])
        context.update(self.env.context)
        context['no_at_date'] = True
        return dict(action, domain=domain, context=context)


    def copy(self, default=None):
        # Check if user is Admin OR if this is an authorized return process
        is_admin = self.env.user.has_group('stock.group_stock_manager')
        is_authorized_return = self.env.context.get('allow_return_copy')

        if not is_admin and not is_authorized_return:
            _logger.warning("Access Denied: User %s tried to duplicate a transfer", self.env.user.name)
            raise UserError(_(
                "Duplicating Transfers is strictly prohibited for your user level. "
                "Please create a new record manually."
            ))
            
        return super(StockPicking, self).copy(default)