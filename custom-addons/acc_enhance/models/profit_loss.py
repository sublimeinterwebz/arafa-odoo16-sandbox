from odoo import models, fields, api
import io, base64, xlsxwriter
from dateutil.relativedelta import relativedelta
from datetime import datetime


class DynamicPLWizard(models.TransientModel):
    _name = 'dynamic.pl.wizard'
    _description = 'Dynamic Profit & Loss Wizard'

    name = fields.Char(string="Display Name", default="Dynamic P&L")
    date_from = fields.Date(
        string='Start', 
        required=True, 
        default=lambda self: datetime.today().replace(month=1, day=1)
    )
    date_to = fields.Date(
        string='End', 
        required=True, 
        default=fields.Date.today
    )
    comparison_mode = fields.Selection([
        ('none', 'No Comparison'),
        ('last_year', 'Same Period Last Year'),
    ], string="Comparison Mode", default='none', required=True)

    comparison_periods = fields.Integer(
        string="Number of Periods", 
        default=2,
        help="The total number of years to display (e.g., 2 shows Current + Last Year)."
    )
    html_report = fields.Html(string="Report Body", sanitize=False)
    excel_file = fields.Binary('Excel File', readonly=True)
    excel_filename = fields.Char('Filename', readonly=True)

    def action_generate_report(self):
        self.ensure_one()

        # 1. Establish Dynamic Multi-Period Framework based on Range
        num_periods = self.comparison_periods if (hasattr(self, 'comparison_periods') and self.comparison_mode == 'last_year') else 1
        if num_periods < 1:
            num_periods = 1

        periods = []
        labels = []
        for i in range(num_periods):
            start = self.date_from - relativedelta(years=i)
            end = self.date_to - relativedelta(years=i)
            periods.append((start, end))
            # Match the image's headers (e.g., "2026", "2025") or use range if single year
            labels.append(f"{end.year}" if num_periods > 1 else f"{start.strftime('%d/%m/%Y')} - {end.strftime('%d/%m/%Y')}")

        # 2. Dynamic Grid Column Scaling & Sizing Rules
        w_name_pct = 35 if num_periods > 2 else (55 if num_periods == 2 else 75)
        rem_width = 100 - w_name_pct
        
        show_variance = (num_periods == 2)
        if show_variance:
            w_col_pct = rem_width * 0.4
            w_var_pct = rem_width * 0.2
        else:
            w_col_pct = rem_width / num_periods
            w_var_pct = 0

        style_name = f"width: {w_name_pct}%;"
        style_col = f"width: {w_col_pct}%;"
        style_var = f"width: {w_var_pct}%;"
        
        min_layout_width = max(1000, 300 + (num_periods * 135))

        # 3. Extract Multi-Period Data Matrices in Parallel
        account_balances = {} 
        p_l_types = ['income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost']
        
        for idx, p in enumerate(periods):
            d_start, d_end = p
            domain = [('account_id.account_type', 'in', p_l_types), ('date', '>=', d_start), ('date', '<=', d_end), ('move_id.state', '=', 'posted')]
            groups = self.env['account.move.line'].read_group(domain, ['balance', 'account_id'], ['account_id'], lazy=False)
            for data in groups:
                if data.get('account_id'):
                    acc_id = data['account_id'][0]
                    if acc_id not in account_balances:
                        account_balances[acc_id] = [0.0] * num_periods
                    account_balances[acc_id][idx] = data['balance'] or 0.0

        accounts_mapped = {acc.id: acc for acc in self.env['account.account'].browse(list(account_balances.keys()))}

        # 4. Initialize Data Storage Arrays corresponding to the P&L Image layout
        sections = {
            'operating_income': {'bals': [0.0] * num_periods, 'rows': ''},
            'cost_of_revenue': {'bals': [0.0] * num_periods, 'rows': ''},
            'other_income': {'bals': [0.0] * num_periods, 'rows': ''},
            'expenses': {'bals': [0.0] * num_periods, 'rows': ''},
            'depreciation': {'bals': [0.0] * num_periods, 'rows': ''},
        }

        def get_var_html(curr, comp):
            if not show_variance: return ""
            if not comp: 
                return f"<div class='text-end text-muted' style='font-size:0.9em; {style_var}'>n/a</div>"
            pct = ((curr - comp) / abs(comp)) * 100
            # Image shows negatives as red, positives as green
            color = "text-danger" if pct < 0 else "text-success"
            return f"<div class='text-end {color} fw-bold' style='font-size:0.9em; {style_var}'>{pct:+.1f}%</div>"

        # DRILL-DOWN INTEGRATION (Formatting completely locked and preserved)
        def get_val_columns(row_class, account_id, name, bals, sign=1):
            col_html = ""
            for b in bals:
                val = b * sign
                col_html += f"<div class='text-end text-muted' style='font-size:0.9em; {style_col}'>{val:,.2f} L.E</div>"
            if show_variance:
                col_html += get_var_html(bals[0] * sign, bals[1] * sign)
                
            gl_url = f"/web/gl_audit_link?date_from={self.date_from}&date_to={self.date_to}&account_id={account_id}"
                
            return f"""<div class='row m-0 {row_class} detail-row d-none py-1 align-items-center'>
                <div class='ps-5 text-muted text-truncate' style='font-size:0.9em; {style_name}'>
                    <a href='{gl_url}' target='_blank' class='p-l-account-link'>{name}</a>
                </div>
                {col_html}
            </div>"""

        # 5. Segment Account Flows (Flipping signs where appropriate for P&L presentation)
        for acc_id, bals in account_balances.items():
            account = accounts_mapped.get(acc_id)
            if not account: continue
            
            name, a_type = account.display_name, account.account_type
            
            if a_type == 'income':
                for i in range(num_periods): sections['operating_income']['bals'][i] += -bals[i]
                sections['operating_income']['rows'] += get_val_columns('operating-income-row', acc_id, name, bals, -1)
            elif a_type == 'expense_direct_cost':
                for i in range(num_periods): sections['cost_of_revenue']['bals'][i] += bals[i]
                sections['cost_of_revenue']['rows'] += get_val_columns('cost-revenue-row', acc_id, name, bals, 1)
            elif a_type == 'income_other':
                for i in range(num_periods): sections['other_income']['bals'][i] += -bals[i]
                sections['other_income']['rows'] += get_val_columns('other-income-row', acc_id, name, bals, -1)
            elif a_type == 'expense':
                for i in range(num_periods): sections['expenses']['bals'][i] += bals[i]
                sections['expenses']['rows'] += get_val_columns('expenses-row', acc_id, name, bals, 1)
            elif a_type == 'expense_depreciation':
                for i in range(num_periods): sections['depreciation']['bals'][i] += bals[i]
                sections['depreciation']['rows'] += get_val_columns('depreciation-row', acc_id, name, bals, 1)

        # 6. P&L Formula Aggregations
        tot_gross_profit = [0.0] * num_periods
        tot_income = [0.0] * num_periods
        tot_expenses = [0.0] * num_periods
        net_profit = [0.0] * num_periods
        
        for idx in range(num_periods):
            # Gross Profit = Operating Income - Cost of Revenue
            tot_gross_profit[idx] = sections['operating_income']['bals'][idx] - sections['cost_of_revenue']['bals'][idx]
            # Total Income = Gross Profit + Other Income
            tot_income[idx] = tot_gross_profit[idx] + sections['other_income']['bals'][idx]
            # Total Expenses = Expenses + Depreciation
            tot_expenses[idx] = sections['expenses']['bals'][idx] + sections['depreciation']['bals'][idx]
            # Net Profit = Total Income - Total Expenses
            net_profit[idx] = tot_income[idx] - tot_expenses[idx]

        def get_header_html(label, bals, padding_class="ps-2"):
            col_html = ""
            for b in bals:
                col_html += f"<div class='text-end' style='{style_col}'>{b:,.2f} L.E</div>"
            if show_variance:
                col_html += get_var_html(bals[0], bals[1])
            return f"<div style='{style_name}' class='{padding_class}'><i class='fa fa-caret-right report-caret text-muted me-2' style='width: 10px;'></i>{label}</div>{col_html}"

        def get_total_row_html(label, bals, is_double=False, padding_class="ps-2"):
            style_line = "border-bottom: 3px double #000;" if is_double else "border-bottom: 1px solid #ccc;"
            col_html = ""
            for b in bals:
                col_html += f"<div class='text-end py-1' style='{style_line} {style_col}'>{b:,.2f} L.E</div>"
            if show_variance:
                col_html += get_var_html(bals[0], bals[1])
            return f"<div class='py-1 {padding_class}' style='{style_name}'>{label}</div>{col_html}"

        # 7. Render Column Headers String Block
        header_cols_html = ""
        for idx, lbl in enumerate(labels):
            header_cols_html += f"<div class='text-end fw-bold text-muted' style='{style_col}'>{lbl}</div>"
        if show_variance:
            header_cols_html += f"<div class='text-end fw-bold text-muted' style='{style_var}'>%</div>"

        # 8. Assemble HTML Structure exactly mirroring the images
        html = f"""
        <div class="container-fluid bg-white p-2 rounded" style="font-family: 'Lucida Grande', Helvetica, Arial, sans-serif; user-select: none;">
            <style>
                .p-l-account-link {{
                    color: inherit !important;
                    text-decoration: none !important;
                    cursor: pointer !important;
                    display: inline-block;
                    width: 100%;
                }}
                .p-l-account-link:hover {{
                    text-decoration: underline !important;
                    color: #714B67 !important; /* Elegant native Odoo Purple highlight on hover */
                }}
            </style>
            <div class="d-flex justify-content-between align-items-center border-bottom pb-2 mb-3">
                <div class="d-flex align-items-center">
                    <h1 class="text-primary m-0 fw-bold me-3">Profit And Loss</h1>
                    <div class="btn-group" role="group">
                        <button type="button" class="btn btn-sm btn-outline-secondary py-0 px-2" style="font-size: 0.8em; height: 22px;" onclick="document.querySelectorAll('.detail-row').forEach(r => r.classList.remove('d-none')); document.querySelectorAll('.report-caret').forEach(i => {{ i.classList.remove('fa-caret-right'); i.classList.add('fa-caret-down'); }});">Expand All</button>
                        <button type="button" class="btn btn-sm btn-outline-secondary py-0 px-2" style="font-size: 0.8em; height: 22px;" onclick="document.querySelectorAll('.detail-row').forEach(r => r.classList.add('d-none')); document.querySelectorAll('.report-caret').forEach(i => {{ i.classList.remove('fa-caret-down'); i.classList.add('fa-caret-right'); }});">Collapse All</button>
                    </div>
                </div>
                <span class="text-muted fw-bold">{self.date_from.strftime('%d/%m/%Y')} to {self.date_to.strftime('%d/%m/%Y')}</span>
            </div>

            <div style="overflow-x: auto; width: 100%;" class="pb-2">
                <div style="min-width: {min_layout_width}px;">

                    <div class="row border-bottom m-0 pb-2 align-items-center" style="font-size:0.9em; background-color:#fdfdfd;">
                        <div class="fw-bold" style="{style_name}">Account Structure</div>
                        {header_cols_html}
                    </div>

                    <div class="row fw-bold m-0 pt-3 pb-1 border-bottom border-2" style="font-size: 1.1em; color: #495057 !important; font-weight: 800 !important;">
                        <div class="col-12 p-0">INCOME</div>
                    </div>
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.operating-income-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Operating Income', sections['operating_income']['bals'])}
                    </div>
                    {sections['operating_income']['rows']}

                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.cost-revenue-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Cost of Revenue', sections['cost_of_revenue']['bals'])}
                    </div>
                    {sections['cost_of_revenue']['rows']}

                    <div class="row fw-bold table-active border-top border-2 m-0 align-items-center" style="background-color: #f8f9fa;">
                        {get_total_row_html('Total Gross Profit', tot_gross_profit, True)}
                    </div>

                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.other-income-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Other Income', sections['other_income']['bals'])}
                    </div>
                    {sections['other_income']['rows']}

                    <div class="row fw-bold table-active border-top border-2 m-0 align-items-center" style="background-color: #f8f9fa !important; font-weight: 800 !important;">
                        {get_total_row_html('Total Income', tot_income, True)}
                    </div>

                    <div class="row fw-bold m-0 pt-4 pb-1 border-bottom border-2" style="font-size: 1.1em; color: #495057 !important; font-weight: 800 !important;">
                        <div class="col-12 p-0">EXPENSES</div>
                    </div>

                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.expenses-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Expenses', sections['expenses']['bals'])}
                    </div>
                    {sections['expenses']['rows']}

                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.depreciation-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Depreciation', sections['depreciation']['bals'])}
                    </div>
                    {sections['depreciation']['rows']}

                    <div class="row fw-bold table-active border-top border-2 m-0 align-items-center" style="background-color: #f8f9fa !important; font-weight: 800 !important;">
                        {get_total_row_html('Total Expenses', tot_expenses, True)}
                    </div>

                    <div style="height: 15px;"></div>

                    <div class="row fw-bold text-white bg-dark m-0 align-items-center" style="font-size: 1.05em; background-color:#212529; font-weight: 800 !important;">
                        {get_total_row_html('NET PROFIT', net_profit, True)}
                    </div>

                </div>
            </div>
        </div>
        """
        self.html_report = html
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Dynamic Profit & Loss',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'main', 
        }
    
    def action_export_pl_excel(self):
        self.ensure_one()
        
        # 1. DATA CALCULATION
        num_periods = self.comparison_periods if (hasattr(self, 'comparison_periods') and self.comparison_mode == 'last_year') else 1
        if num_periods < 1: num_periods = 1
        periods = [(self.date_from - relativedelta(years=i), self.date_to - relativedelta(years=i)) for i in range(num_periods)]

        account_balances = {}
        p_l_types = ['income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost']
        
        for idx, (d_start, d_end) in enumerate(periods):
            domain = [('account_id.account_type', 'in', p_l_types), ('date', '>=', d_start), ('date', '<=', d_end), ('move_id.state', '=', 'posted')]
            groups = self.env['account.move.line'].read_group(domain, ['balance', 'account_id'], ['account_id'], lazy=False)
            for data in groups:
                if data.get('account_id'):
                    acc_id = data['account_id'][0]
                    if acc_id not in account_balances: account_balances[acc_id] = [0.0] * num_periods
                    account_balances[acc_id][idx] = data['balance'] or 0.0

        accounts_mapped = {acc.id: acc for acc in self.env['account.account'].browse(list(account_balances.keys()))}
        
        sections = {
            'operating_income': {'name': 'Operating Income', 'bals': [0.0]*num_periods, 'details': []},
            'cost_of_revenue': {'name': 'Cost of Revenue', 'bals': [0.0]*num_periods, 'details': []},
            'other_income': {'name': 'Other Income', 'bals': [0.0]*num_periods, 'details': []},
            'expenses': {'name': 'Expenses', 'bals': [0.0]*num_periods, 'details': []},
            'depreciation': {'name': 'Depreciation', 'bals': [0.0]*num_periods, 'details': []},
        }

        for acc_id, bals in account_balances.items():
            account = accounts_mapped.get(acc_id)
            if not account: continue
            detail = {'name': account.display_name, 'bals': bals}
            
            if account.account_type == 'income':
                for i in range(num_periods): sections['operating_income']['bals'][i] += -bals[i]
                sections['operating_income']['details'].append(detail)
            elif account.account_type == 'expense_direct_cost':
                for i in range(num_periods): sections['cost_of_revenue']['bals'][i] += bals[i]
                sections['cost_of_revenue']['details'].append(detail)
            elif account.account_type == 'income_other':
                for i in range(num_periods): sections['other_income']['bals'][i] += -bals[i]
                sections['other_income']['details'].append(detail)
            elif account.account_type == 'expense':
                for i in range(num_periods): sections['expenses']['bals'][i] += bals[i]
                sections['expenses']['details'].append(detail)
            elif account.account_type == 'expense_depreciation':
                for i in range(num_periods): sections['depreciation']['bals'][i] += bals[i]
                sections['depreciation']['details'].append(detail)

        # 2. EXCEL GENERATION
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = workbook.add_worksheet('Profit and Loss')
        
        # Formats
        title_fmt = workbook.add_format({'bold': True, 'font_size': 16, 'align': 'center'})
        bold = workbook.add_format({'bold': True})
        money = workbook.add_format({'num_format': '#,##0.00'})
        bold_money = workbook.add_format({'bold': True, 'num_format': '#,##0.00'})
        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#D3D3D3', 'border': 1, 'align': 'center'})
        net_profit_fmt = workbook.add_format({'bold': True, 'bg_color': '#212529', 'font_color': '#FFFFFF', 'num_format': '#,##0.00'})

        ws.set_column(0, 0, 40)
        ws.set_column(1, 5, 15)

        # Title and Dates
        ws.merge_range('A1:C1', 'Profit and Loss', title_fmt)
        ws.write('A2', f"{self.date_from.strftime('%d/%m/%Y')} to {self.date_to.strftime('%d/%m/%Y')}", bold)
        
        # Period Headers
        row = 3
        ws.write(row, 0, "Account Structure", header_fmt)
        for i in range(num_periods):
            year_label = (self.date_to - relativedelta(years=i)).year
            ws.write(row, i + 1, str(year_label), header_fmt)
        row += 1

        def write_section(row, sec_key):
            data = sections[sec_key]
            ws.write(row, 0, data['name'].upper(), bold)
            for idx, val in enumerate(data['bals']):
                ws.write(row, idx + 1, val, bold_money)
            row += 1
            for detail in data['details']:
                ws.write(row, 0, "  " + detail['name'])
                for idx, val in enumerate(detail['bals']):
                    ws.write(row, idx + 1, val, money)
                row += 1
            return row + 1

        # WRITE INCOME
        ws.write(row, 0, "INCOME", bold)
        row += 1
        for key in ['operating_income', 'cost_of_revenue', 'other_income']:
            row = write_section(row, key)
            
        # WRITE EXPENSES
        ws.write(row, 0, "EXPENSES", bold)
        row += 1
        for key in ['expenses', 'depreciation']:
            row = write_section(row, key)

        # NET PROFIT CALCULATION
        net_profit = [
            (sections['operating_income']['bals'][i] - sections['cost_of_revenue']['bals'][i] + sections['other_income']['bals'][i]) - 
            (sections['expenses']['bals'][i] + sections['depreciation']['bals'][i])
            for i in range(num_periods)
        ]

        row += 1
        ws.write(row, 0, "NET PROFIT", net_profit_fmt)
        for idx, val in enumerate(net_profit):
            ws.write(row, idx + 1, val, net_profit_fmt)

        workbook.close()
        self.excel_file = base64.b64encode(output.getvalue())
        self.excel_filename = f"Profit_Loss_{self.date_to}.xlsx"
        
        return {
            'type': 'ir.actions.act_url', 
            'url': f'/web/content/?model=dynamic.pl.wizard&id={self.id}&field=excel_file&filename_field=excel_filename&download=true', 
            'target': 'self'
        }