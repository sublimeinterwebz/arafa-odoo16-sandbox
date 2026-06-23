from odoo import models, fields, tools

class GLAudit(models.Model):
    _name = 'gl.audit'
    _description = 'GL Audit with Running Balance'
    _auto = False 
    _order = 'date asc, id asc'

    date = fields.Date(string="Date", readonly=True)
    move_id = fields.Many2one('account.move', string="Journal Entry", readonly=True)
    account_id = fields.Many2one('account.account', string="Account", readonly=True)
    debit = fields.Float(string="Debit", readonly=True)
    credit = fields.Float(string="Credit", readonly=True)
    
    # NEW: This field calculates per row, so the group header will SUM it to show the true total balance.
    balancer = fields.Float(string="Balance", readonly=True)
    
    # FIX: group_operator=False prevents Odoo from adding up the running sums in the group header.
    running_balance = fields.Float(string="Running Balance", readonly=True, group_operator=False)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    aml.id as id,
                    aml.date,
                    aml.move_id,
                    aml.account_id,
                    aml.debit,
                    aml.credit,
                    (aml.debit - aml.credit) as balancer,
                    SUM(aml.debit - aml.credit) OVER (
                        PARTITION BY aml.account_id 
                        ORDER BY aml.date, aml.id
                    ) as running_balance
                FROM
                    account_move_line aml
                JOIN 
                    account_move am ON aml.move_id = am.id
                WHERE
                    am.state = 'posted'
            )
        """ % self._table)


from odoo import models, fields, api

class GLAuditWizard(models.TransientModel):
    _name = 'gl.audit.wizard'
    _description = 'GL Audit HTML Report'

    date_from = fields.Date(string="From Date", required=True)
    date_to = fields.Date(string="To Date", required=True)
    account_ids = fields.Many2many('account.account', string="Specific Accounts")
    
    # Change this line:
    html_report = fields.Html(string="Report", readonly=True, sanitize=False)

    def action_generate_report(self):
        self.ensure_one()
        
        # 1. Start building the HTML table
        html = '''
            <style>
                .gl-table { width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 13px; }
                .gl-table th { border-bottom: 2px solid #dee2e6; padding: 8px; text-align: right; background-color: #f8f9fa; }
                .gl-table td { border-bottom: 1px solid #dee2e6; padding: 6px 8px; text-align: right; }
                .gl-table .text-left { text-align: left; }
                .gl-header { font-weight: bold; background-color: #e9ecef; }
                .gl-initial { color: #6c757d; font-style: italic; }
            </style>
            <table class="gl-table">
                <thead>
                    <tr>
                        <th class="text-left">Date</th>
                        <th class="text-left">Journal Entry</th>
                        <th class="text-left">Partner</th>
                        <th class="text-left">Label</th>
                        <th>Debit</th>
                        <th>Credit</th>
                        <th>Balance</th>
                    </tr>
                </thead>
                <tbody>
        '''

        # 2. Define our search domains
        domain_init = [('date', '<', self.date_from), ('move_id.state', '=', 'posted')]
        domain_lines = [('date', '>=', self.date_from), ('date', '<=', self.date_to), ('move_id.state', '=', 'posted')]

        if self.account_ids:
            domain_init.append(('account_id', 'in', self.account_ids.ids))
            domain_lines.append(('account_id', 'in', self.account_ids.ids))

        # 3. Fetch Accounts
        accounts = self.env['account.account'].search([('id', 'in', self.account_ids.ids)] if self.account_ids else [])

        for account in accounts:
            # A. Calculate Initial Balance (All time prior to date_from)
            init_moves = self.env['account.move.line'].read_group(
                domain_init + [('account_id', '=', account.id)],
                ['debit', 'credit'], ['account_id']
            )
            initial_balance = (init_moves[0]['debit'] - init_moves[0]['credit']) if init_moves else 0.0

            # B. Fetch Transactions for the period (ISSUE 2 FIX: Sorted by date, then id)
            lines = self.env['account.move.line'].search(
                domain_lines + [('account_id', '=', account.id)],
                order='date asc, id asc'
            )

            # Skip if account has no activity and zero balance
            if not lines and initial_balance == 0:
                continue

            # C. Calculate totals for the Account Header
            period_debit = sum(lines.mapped('debit'))
            period_credit = sum(lines.mapped('credit'))
            final_balance = initial_balance + period_debit - period_credit

            # D. Render Account Header (ISSUE 1 FIX: Grouped properly, NO summed running totals)
            html += f'''
                <tr class="gl-header">
                    <td colspan="4" class="text-left">▶ {account.code} - {account.name}</td>
                    <td>{period_debit:,.2f}</td>
                    <td>{period_credit:,.2f}</td>
                    <td>{final_balance:,.2f}</td>
                </tr>
            '''

            # E. Render Initial Balance Row (ISSUE 3 FIX)
            html += f'''
                <tr class="gl-initial">
                    <td colspan="4" class="text-left" style="padding-left: 30px;">Initial Balance</td>
                    <td></td>
                    <td></td>
                    <td>{initial_balance:,.2f}</td>
                </tr>
            '''

            # F. Render Transaction Rows (ISSUE 4 FIX: Dynamic running balance)
            running_balance = initial_balance
            for line in lines:
                running_balance += (line.debit - line.credit)
                partner_name = line.partner_id.name or ''
                move_name = line.move_id.name or ''
                label = line.name or ''
                date_str = line.date.strftime("%d/%m/%Y")

                html += f'''
                    <tr>
                        <td class="text-left" style="padding-left: 30px;">{date_str}</td>
                        <td class="text-left">{move_name}</td>
                        <td class="text-left">{partner_name}</td>
                        <td class="text-left">{label}</td>
                        <td>{line.debit:,.2f}</td>
                        <td>{line.credit:,.2f}</td>
                        <td>{running_balance:,.2f}</td>
                    </tr>
                '''

        html += '</tbody></table>'
        self.html_report = html

        # REMOVE the return { 'type': 'ir.actions.act_window'... } block.
        # Just return True or nothing. Odoo will automatically update the screen.
        return True