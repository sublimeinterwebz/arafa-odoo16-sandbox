from odoo import models, fields, api

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    journal_item_ids = fields.One2many(
        'account.move.line', 
        compute='_compute_journal_items', 
        string='Journal Items',
        store=False
    )

    from_rbill= fields.Boolean(string='From Rbill',default=False)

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
