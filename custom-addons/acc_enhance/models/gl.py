from odoo import models, fields, tools, api
from datetime import datetime
import io
import base64
import xlsxwriter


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
    _description = 'GL Audit Report'

    name = fields.Char(string="Display Name", default="General Ledger Audit Report")
    date_from = fields.Date(string="From Date", required=True, default=lambda self: datetime.today().replace(month=1, day=1))
    date_to = fields.Date(string="To Date", required=True, default=fields.Date.today)
    account_ids = fields.Many2many('account.account', string="Specific Accounts")
    
    # Change this line:
    html_report = fields.Html(string="Report", readonly=True, sanitize=False)

    # NEW FIELDS: Used to temporarily hold the Excel file for downloading
    excel_file = fields.Binary(string="Excel File", readonly=True)
    excel_filename = fields.Char(string="Excel Filename", readonly=True)

    def action_generate_report(self):
        self.ensure_one()
        
        # 1. Start building the HTML table layout with native Odoo-like styling
        html = '''
            <style>
                /* NATIVE ODOO TYPOGRAPHY & LAYOUT */
                .gl-table { 
                    width: 100%; 
                    border-collapse: collapse; 
                    margin-top: 10px; 
                    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif;
                    font-size: 13px; 
                    color: #212529;
                }
                
                /* CLEAN HEADERS WITH NO VERTICAL BORDERS */
                .gl-table th { 
                    border-bottom: 2px solid #ced4da; 
                    padding: 10px 12px; 
                    text-align: right; 
                    background-color: #f8f9fa; 
                    font-weight: 600;
                    color: #495057;
                    text-transform: uppercase;
                    font-size: 11px;
                    letter-spacing: 0.5px;
                }
                
                /* ROW DESIGN & SUBTLE HORIZONTAL LINES */
                .gl-table td { 
                    border-bottom: 1px solid #e9ecef; 
                    padding: 9px 12px; 
                    text-align: right; 
                    vertical-align: middle; 
                }
                .gl-table .text-left { text-align: left; }
                .gl-table .text-center { text-align: center; }
                
                /* ACCOUNT HEADER ROW */
                .gl-header { 
                    font-weight: bold; 
                    background-color: #f1f3f5; 
                    color: #111111;
                }
                .gl-header td {
                    border-bottom: 1px solid #dee2e6;
                }
                
                /* INITIAL BALANCE ROW */
                .gl-initial { 
                    color: #6c757d; 
                    font-style: italic; 
                    background-color: #fafbfc;
                }
                
                /* HOVER EFFECT ON TRANSACTION ROWS SIMULATING ODOO LIST VIEW */
                tr.gl-child:hover { 
                    background-color: #f8f9fa; 
                }
                
                /* NATIVE ODOO LINK STYLE */
                .gl-odoo-link {
                    color: #714B67; /* Odoo Corporate Purple */
                    text-decoration: none;
                    font-weight: 500;
                }
                .gl-odoo-link:hover {
                    text-decoration: underline;
                    color: #5a3c52;
                }
                
                /* PURE CSS EXPAND/COLLAPSE LOGIC */
                .gl-account-group:has(.gl-toggle:not(:checked)) .gl-child {
                    display: none !important;
                }
                .gl-account-group:has(.gl-toggle:checked) .gl-arrow::before {
                    content: "▼ ";
                    display: inline-block;
                    margin-right: 6px;
                    color: #714B67;
                }
                .gl-account-group:has(.gl-toggle:not(:checked)) .gl-arrow::before {
                    content: "▶ ";
                    display: inline-block;
                    margin-right: 6px;
                    color: #6c757d;
                }
            </style>
            
            <table class="gl-table">
                <thead>
                    <tr>
                        <th class="text-left" style="width: 10%;">Date</th>
                        <th class="text-left" style="width: 15%;">Journal Entry</th>
                        <th class="text-left" style="width: 20%;">Partner</th>
                        <th class="text-left" style="width: 25%;">Label</th>
                        <th style="width: 10%;">Debit</th>
                        <th style="width: 10%;">Credit</th>
                        <th style="width: 12%;">Balance</th>
                    </tr>
                </thead>
        '''

        # 2. Define search domains
        domain_init = [('date', '<', self.date_from), ('move_id.state', '=', 'posted')]
        domain_lines = [('date', '>=', self.date_from), ('date', '<=', self.date_to), ('move_id.state', '=', 'posted')]

        if self.account_ids:
            domain_init.append(('account_id', 'in', self.account_ids.ids))
            domain_lines.append(('account_id', 'in', self.account_ids.ids))

        # 3. Fetch Accounts
        accounts = self.env['account.account'].search([('id', 'in', self.account_ids.ids)] if self.account_ids else [])

        for account in accounts:
            # A. Calculate Initial Balance
            init_moves = self.env['account.move.line'].read_group(
                domain_init + [('account_id', '=', account.id)],
                ['debit', 'credit'], ['account_id']
            )
            initial_balance = (init_moves[0]['debit'] - init_moves[0]['credit']) if init_moves else 0.0

            # B. Fetch Period Lines
            lines = self.env['account.move.line'].search(
                domain_lines + [('account_id', '=', account.id)],
                order='date asc, id asc'
            )

            if not lines and initial_balance == 0:
                continue

            # C. Calculate totals for Account Header
            period_debit = sum(lines.mapped('debit'))
            period_credit = sum(lines.mapped('credit'))
            final_balance = initial_balance + period_debit - period_credit

            # D. Render Account Header
            html += f'''
                <tbody class="gl-account-group">
                    <tr class="gl-header">
                        <td colspan="4" class="text-left">
                            <input type="checkbox" id="toggle_{account.id}" class="gl-toggle" style="display:none;" checked="checked"/>
                            <label for="toggle_{account.id}" style="cursor:pointer; user-select:none; display:inline-block; width:100%; margin:0; font-weight:600;">
                                <span class="gl-arrow"></span> {account.code} - {account.name}
                            </label>
                        </td>
                        <td>{period_debit:,.2f}</td>
                        <td>{period_credit:,.2f}</td>
                        <td>{final_balance:,.2f}</td>
                    </tr>
            '''

            # E. Render Initial Balance Row
            html += f'''
                <tr class="gl-initial gl-child">
                    <td colspan="4" class="text-left" style="padding-left: 32px;">Initial Balance</td>
                    <td></td>
                    <td></td>
                    <td style="font-weight: 500;">{initial_balance:,.2f}</td>
                </tr>
            '''

            # F. Render Transaction Rows with Embedded Links
            running_balance = initial_balance
            for line in lines:
                running_balance += (line.debit - line.credit)
                move = line.move_id
                
                partner_name = line.partner_id.name or ''
                move_name = move.name or ''
                label = line.name or ''
                date_str = line.date.strftime("%d/%m/%Y")

                # NATIVE ODOO HASH ROUTE
                view_url = f"/web#id={move.id}&model=account.move&view_type=form"

                html += f'''
                    <tr class="gl-child">
                        <td class="text-left" style="padding-left: 32px; color: #495057;">{date_str}</td>
                        <td class="text-left">
                            <a href="{view_url}" target="_blank" class="gl-odoo-link">
                                {move_name}
                            </a>
                        </td>
                        <td class="text-left" style="color: #495057;">{partner_name}</td>
                        <td class="text-left" style="color: #495057;">{label}</td>
                        <td>{line.debit:,.2f}</td>
                        <td>{line.credit:,.2f}</td>
                        <td style="font-weight: 500; color: #111111;">{running_balance:,.2f}</td>
                    </tr>
                '''
                
            html += '</tbody>'

        html += '</table>'
        self.html_report = html

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'main',
            'flags': {'initial_mode': 'edit'},
        }

    def action_export_excel(self):
        self.ensure_one()
        
        # 1. Initialize Workbook Stream
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})

        # 2. Define Styles / Formats
        title_format = workbook.add_format({'bold': True, 'font_size': 14, 'font_color': '#212529'})
        meta_format = workbook.add_format({'italic': True, 'font_size': 10, 'font_color': '#495057'})
        header_format = workbook.add_format({'bold': True, 'bg_color': '#F8F9FA', 'border': 1, 'align': 'center'})
        
        initial_format = workbook.add_format({'italic': True, 'font_color': '#6C757D', 'bg_color': '#FCFDFE'})
        initial_num = workbook.add_format({'italic': True, 'font_color': '#6C757D', 'bg_color': '#FCFDFE', 'num_format': '#,##0.00'})
        
        data_left = workbook.add_format({'border': 1, 'align': 'left'})
        data_right_num = workbook.add_format({'border': 1, 'align': 'right', 'num_format': '#,##0.00'})
        
        total_label_format = workbook.add_format({'bold': True, 'bg_color': '#E9ECEF', 'border': 1, 'align': 'left'})
        total_num_format = workbook.add_format({'bold': True, 'bg_color': '#E9ECEF', 'border': 1, 'num_format': '#,##0.00'})

        # 3. Fetch Data & Build Search Domains
        domain_init = [('date', '<', self.date_from), ('move_id.state', '=', 'posted')]
        domain_lines = [('date', '>=', self.date_from), ('date', '<=', self.date_to), ('move_id.state', '=', 'posted')]

        if self.account_ids:
            domain_init.append(('account_id', 'in', self.account_ids.ids))
            domain_lines.append(('account_id', 'in', self.account_ids.ids))

        accounts = self.env['account.account'].search([('id', 'in', self.account_ids.ids)] if self.account_ids else [])
        
        # Track added sheets to ensure Excel compliance
        seen_sheet_names = set()
        sheets_added = False

        # 4. Loop over accounts to build individual sheets
        for account in accounts:
            # A. Calculate Balances
            init_moves = self.env['account.move.line'].read_group(
                domain_init + [('account_id', '=', account.id)],
                ['debit', 'credit'], ['account_id']
            )
            initial_balance = (init_moves[0]['debit'] - init_moves[0]['credit']) if init_moves else 0.0

            lines = self.env['account.move.line'].search(
                domain_lines + [('account_id', '=', account.id)],
                order='date asc, id asc'
            )

            # Skip writing a tab if the account contains absolutely no history or balances
            if not lines and initial_balance == 0:
                continue

            # B. CRITICAL: Clean and Sanitize the Excel Sheet Name
            clean_name = f"{account.code} - {account.name}"
            for forbidden_char in "[]:*?/\\":
                clean_name = clean_name.replace(forbidden_char, "")
            
            # Truncate to maximum Excel threshold (31 chars)
            sheet_name = clean_name[:31]
            
            # De-duplicate names if truncation creates matching sheet names
            counter = 1
            while sheet_name in seen_sheet_names:
                suffix = f"_{counter}"
                sheet_name = f"{clean_name[:31 - len(suffix)]}{suffix}"
                counter += 1
            
            seen_sheet_names.add(sheet_name)

            # C. Create Worksheet for this specific Account
            sheet = workbook.add_worksheet(sheet_name)
            sheets_added = True

            # Set Column Widths
            sheet.set_column('A:A', 12)  # Date
            sheet.set_column('B:B', 20)  # Journal Entry
            sheet.set_column('C:C', 25)  # Partner
            sheet.set_column('D:D', 35)  # Label
            sheet.set_column('E:G', 16)  # Debit, Credit, Balance

            # D. Write Header Metadata blocks
            sheet.write('A1', f'Account Audit: {account.code} - {account.name}', title_format)
            sheet.write('A2', f'Statement Period: {self.date_from.strftime("%d/%m/%Y")} to {self.date_to.strftime("%d/%m/%Y")}', meta_format)
            
            headers = ['Date', 'Journal Entry', 'Partner', 'Label', 'Debit', 'Credit', 'Balance']
            for col_num, header in enumerate(headers):
                sheet.write(4, col_num, header, header_format)

            # E. Write Initial Balance Row
            sheet.merge_range(5, 0, 5, 3, '    Initial Balance', initial_format)
            sheet.write(5, 4, '', initial_num)
            sheet.write(5, 5, '', initial_num)
            sheet.write(5, 6, initial_balance, initial_num)

            # F. Write Transaction Rows
            row = 6
            running_balance = initial_balance
            for line in lines:
                running_balance += (line.debit - line.credit)
                
                sheet.write(row, 0, line.date.strftime("%d/%m/%Y"), data_left)
                sheet.write(row, 1, line.move_id.name or '', data_left)
                sheet.write(row, 2, line.partner_id.name or '', data_left)
                sheet.write(row, 3, line.name or '', data_left)
                sheet.write(row, 4, line.debit, data_right_num)
                sheet.write(row, 5, line.credit, data_right_num)
                sheet.write(row, 6, running_balance, data_right_num)
                row += 1
            
            # G. Write Tab Summary Totals Row
            period_debit = sum(lines.mapped('debit'))
            period_credit = sum(lines.mapped('credit'))
            final_balance = initial_balance + period_debit - period_credit

            sheet.merge_range(row, 0, row, 3, 'Total Ending Balance', total_label_format)
            sheet.write(row, 4, period_debit, total_num_format)
            sheet.write(row, 5, period_credit, total_num_format)
            sheet.write(row, 6, final_balance, total_num_format)

        # 5. Excel Fallback: Excel crashes if a workbook contains zero sheets
        if not sheets_added:
            workbook.add_worksheet('No Data Found')

        # 6. Save Workbook Stream into the transient field
        workbook.close()
        output.seek(0)
        
        filename = f"GL_Audit_{self.date_from}_to_{self.date_to}.xlsx"
        self.write({
            'excel_file': base64.b64encode(output.read()),
            'excel_filename': filename
        })
        output.close()

        # 7. Execute Browser Download Trigger
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model=gl.audit.wizard&id={self.id}&field=excel_file&filename={filename}&download=true',
            'target': 'new',
        }