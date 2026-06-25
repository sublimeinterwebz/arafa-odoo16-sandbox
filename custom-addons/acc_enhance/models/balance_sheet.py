from odoo import models, fields, api
from odoo.exceptions import ValidationError  # <-- Fixed core import namespace
from datetime import datetime
from dateutil.relativedelta import relativedelta

class BalanceSheetWizard(models.TransientModel):
    _name = 'custom.balance.sheet.wizard'
    _description = 'Custom Dynamic Balance Sheet'

    name = fields.Char(string="Display Name", default="Dynamic Balance Sheet")
    date_to = fields.Date(string="As of Date", default=fields.Date.context_today, required=True)
    html_report = fields.Html(string="Report Body", sanitize=False)
    excel_file = fields.Binary(string="Excel File", readonly=True)
    excel_filename = fields.Char(string="Excel Filename", readonly=True)
    
    comparison_mode = fields.Selection([
        ('none', 'No Comparison'),
        ('last_year', 'Same Period Last Year'),
    ], string="Comparison Mode", default='none', required=True)

    comparison_periods = fields.Integer(
        string="Number of Periods", 
        default=2,
        help="The total number of years to display (e.g., 2 shows Current + Last Year)."
    )

    @api.constrains('comparison_periods')
    def _check_comparison_periods(self):
        for record in self:
            if record.comparison_mode == 'last_year' and record.comparison_periods < 1:
                raise ValidationError("The number of comparison periods must be at least 1.")
    
    def action_compute_report(self):
        self.ensure_one()

        # 1. Establish Dynamic Multi-Period Framework
        num_periods = self.comparison_periods if (hasattr(self, 'comparison_periods') and self.comparison_mode == 'last_year') else 1
        if num_periods < 1:
            num_periods = 1

        dates = []
        labels = []
        for i in range(num_periods):
            d = self.date_to - relativedelta(years=i)
            dates.append(d)
            labels.append(f"As of {d.strftime('%d/%m/%Y')}" if num_periods > 1 else "Balance")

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
        
        for idx, d in enumerate(dates):
            domain = [('date', '<=', d), ('move_id.state', '=', 'posted')]
            groups = self.env['account.move.line'].read_group(domain, ['balance', 'account_id'], ['account_id'], lazy=False)
            for data in groups:
                if data.get('account_id'):
                    acc_id = data['account_id'][0]
                    if acc_id not in account_balances:
                        account_balances[acc_id] = [0.0] * num_periods
                    account_balances[acc_id][idx] = data['balance'] or 0.0

        accounts_mapped = {acc.id: acc for acc in self.env['account.account'].browse(list(account_balances.keys()))}

        # 4. Initialize Data Storage Arrays
        sections = {
            'bank_cash': {'bals': [0.0] * num_periods, 'rows': ''},
            'receivables': {'bals': [0.0] * num_periods, 'rows': ''},
            'current_assets': {'bals': [0.0] * num_periods, 'rows': ''},
            'prepayments': {'bals': [0.0] * num_periods, 'rows': ''},
            'fixed_assets': {'bals': [0.0] * num_periods, 'rows': ''},
            'non_current_assets': {'bals': [0.0] * num_periods, 'rows': ''},
            'current_liabilities': {'bals': [0.0] * num_periods, 'rows': ''},
            'payables': {'bals': [0.0] * num_periods, 'rows': ''},
            'non_current_liabilities': {'bals': [0.0] * num_periods, 'rows': ''},
            'paid_in_capital': {'bals': [0.0] * num_periods, 'rows': ''},
            'unallocated_earnings_accounts': {'bals': [0.0] * num_periods, 'rows': ''},
        }

        # Calculate exact 3-month lookback period for the Drill-Down Wizard
        bs_date_to_str = self.date_to.strftime('%Y-%m-%d')
        bs_date_from_str = (self.date_to - relativedelta(months=3)).strftime('%Y-%m-%d')

        def get_var_html(curr, comp):
            if not show_variance: return ""
            if not comp: 
                return f"<div class='text-end text-muted' style='font-size:0.9em; {style_var}'>100.0%</div>" if curr else f"<div class='text-end text-muted' style='font-size:0.9em; {style_var}'>0.0%</div>"
            pct = ((curr - comp) / abs(comp)) * 100
            color = "text-danger" if pct < 0 else "text-success"
            return f"<div class='text-end {color} fw-bold' style='font-size:0.9em; {style_var}'>{pct:+.1f}%</div>"

        def get_val_columns(row_class, name, bals, acc_id, sign=1):
            col_html = ""
            for b in bals:
                val = b * sign
                col_html += f"<div class='text-end text-muted' style='font-size:0.9em; {style_col}'>{val:,.2f} L.E</div>"
            if show_variance:
                col_html += get_var_html(bals[0] * sign, bals[1] * sign)
            
            # Formulate the drill-down link using the 3-month lookback
            link_url = f"/web/gl_audit_link?date_from={bs_date_from_str}&date_to={bs_date_to_str}&account_id={acc_id}"
                
            return f"""<div class='row m-0 {row_class} detail-row py-1 align-items-center'>
                <div class='ps-5 text-muted' style='font-size:0.9em; {style_name}'><a href='{link_url}' style='text-decoration: none; color: inherit;'>{name}</a></div>
                {col_html}
            </div>"""

        # 5. Segment Account Flows
        for acc_id, bals in account_balances.items():
            account = accounts_mapped.get(acc_id)
            if not account: continue
            
            name, a_type = account.display_name, account.account_type
            
            if a_type == 'asset_cash':
                for i in range(num_periods): sections['bank_cash']['bals'][i] += bals[i]
                sections['bank_cash']['rows'] += get_val_columns('bank-cash-row', name, bals, acc_id, 1)
            elif a_type == 'asset_receivable':
                for i in range(num_periods): sections['receivables']['bals'][i] += bals[i]
                sections['receivables']['rows'] += get_val_columns('receivables-row', name, bals, acc_id, 1)
            elif a_type == 'asset_current':
                for i in range(num_periods): sections['current_assets']['bals'][i] += bals[i]
                sections['current_assets']['rows'] += get_val_columns('current-assets-row', name, bals, acc_id, 1)
            elif a_type == 'asset_prepayments':
                for i in range(num_periods): sections['prepayments']['bals'][i] += bals[i]
                sections['prepayments']['rows'] += get_val_columns('prepayments-row', name, bals, acc_id, 1)
            elif a_type == 'asset_fixed':
                for i in range(num_periods): sections['fixed_assets']['bals'][i] += bals[i]
                sections['fixed_assets']['rows'] += get_val_columns('fixed-assets-row', name, bals, acc_id, 1)
            elif a_type == 'asset_non_current':
                for i in range(num_periods): sections['non_current_assets']['bals'][i] += bals[i]
                sections['non_current_assets']['rows'] += get_val_columns('non-current-assets-row', name, bals, acc_id, 1)
            elif a_type in ['liability_current', 'liability_credit_card']:
                for i in range(num_periods): sections['current_liabilities']['bals'][i] += -bals[i]
                sections['current_liabilities']['rows'] += get_val_columns('current-liab-row', name, bals, acc_id, -1)
            elif a_type == 'liability_payable':
                for i in range(num_periods): sections['payables']['bals'][i] += -bals[i]
                sections['payables']['rows'] += get_val_columns('payables-row', name, bals, acc_id, -1)
            elif a_type == 'liability_non_current':
                for i in range(num_periods): sections['non_current_liabilities']['bals'][i] += -bals[i]
                sections['non_current_liabilities']['rows'] += get_val_columns('non-current-liab-row', name, bals, acc_id, -1)
            elif a_type == 'equity':
                for i in range(num_periods): sections['paid_in_capital']['bals'][i] += -bals[i]
                sections['paid_in_capital']['rows'] += get_val_columns('paid-capital-row', name, bals, acc_id, -1)
            elif a_type == 'equity_unallocated':
                for i in range(num_periods): sections['unallocated_earnings_accounts']['bals'][i] += -bals[i]
                sections['unallocated_earnings_accounts']['rows'] += get_val_columns('unallocated-row', name, bals, acc_id, -1)

        # 6. Advanced Historical Year-Bounded P&L Calculation Matrix
        p_l_types = ['income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost']
        curr_year_earns = []
        ret_earns = []
        
        for idx, d in enumerate(dates):
            f_start = datetime.strptime(f"{d.year}-01-01", "%Y-%m-%d").date()
            domain_base = [('date', '<=', d), ('move_id.state', '=', 'posted')]
            
            cye = self.env['account.move.line'].read_group([('account_id.account_type', 'in', p_l_types), ('date', '>=', f_start)] + domain_base, ['balance'], [])
            re = self.env['account.move.line'].read_group([('account_id.account_type', 'in', p_l_types), ('date', '<', f_start)] + domain_base, ['balance'], [])
            
            cye_val = -(cye[0]['balance'] or 0.0) if cye and cye[0].get('balance') else 0.0
            re_val = -(re[0]['balance'] or 0.0) if re and re[0].get('balance') else 0.0
            
            curr_year_earns.append(cye_val)
            ret_earns.append(re_val)

        # 7. Financial Balance Sheets Aggregate Rollups
        tot_ast = [0.0] * num_periods
        tot_liab = [0.0] * num_periods
        tot_unallocated = [0.0] * num_periods
        tot_eq = [0.0] * num_periods
        
        for idx in range(num_periods):
            tot_ast[idx] = sum(sections[k]['bals'][idx] for k in ['bank_cash', 'receivables', 'current_assets', 'prepayments', 'fixed_assets', 'non_current_assets'])
            tot_liab[idx] = sum(sections[k]['bals'][idx] for k in ['current_liabilities', 'payables', 'non_current_liabilities'])
            tot_unallocated[idx] = sections['unallocated_earnings_accounts']['bals'][idx] + ret_earns[idx] + curr_year_earns[idx]
            tot_eq[idx] = tot_unallocated[idx] + sections['paid_in_capital']['bals'][idx]

        def get_header_html(label, bals):
            col_html = ""
            for b in bals:
                col_html += f"<div class='text-end' style='{style_col}'>{b:,.2f} L.E</div>"
            if show_variance:
                col_html += get_var_html(bals[0], bals[1])
            return f"<div style='{style_name}'><i class='fa fa-caret-down report-caret text-muted me-2' style='width: 10px;'></i>{label}</div>{col_html}"

        def get_total_row_html(label, bals, is_double=False):
            style_line = "border-bottom: 3px double #000;" if is_double else ""
            col_html = ""
            for b in bals:
                col_html += f"<div class='text-end py-2' style='{style_line} {style_col}'>{b:,.2f} L.E</div>"
            if show_variance:
                col_html += get_var_html(bals[0], bals[1])
            return f"<div class='py-2' style='{style_name}'>{label}</div>{col_html}"

        # 8. Render Column Headers String Block
        header_cols_html = ""
        for idx, lbl in enumerate(labels):
            color_class = "text-primary" if idx == 0 else "text-muted"
            header_cols_html += f"<div class='text-end fw-bold {color_class}' style='{style_col}'>{lbl}</div>"
        if show_variance:
            header_cols_html += f"<div class='text-end fw-bold text-muted' style='{style_var}'>%</div>"

        retained_cells = ""
        cye_cells = ""
        total_liab_eq_cells = ""
        for idx in range(num_periods):
            retained_cells += f"<div class='text-end text-muted' style='font-size: 0.9em; {style_col}'>{ret_earns[idx]:,.2f} L.E</div>"
            cye_cells += f"<div class='text-end text-muted' style='font-size: 0.9em; {style_col}'>{curr_year_earns[idx]:,.2f} L.E</div>"
            total_liab_eq_cells += f"<div style='{style_col}' class='text-end py-2'>{(tot_liab[idx] + tot_eq[idx]):,.2f} L.E</div>"
        if show_variance:
            retained_cells += get_var_html(ret_earns[0], ret_earns[1])
            cye_cells += get_var_html(curr_year_earns[0], curr_year_earns[1])
            total_liab_eq_cells += f"<div style='{style_var}' class='text-end py-2'></div>"

        html = f"""
        <div class="container-fluid bg-white p-2 rounded" style="font-family: 'Lucida Grande', Helvetica, Arial, sans-serif; user-select: none;">
            <div class="d-flex justify-content-between align-items-center border-bottom pb-2 mb-3">
                <div class="d-flex align-items-center">
                    <h1 class="text-primary m-0 fw-bold me-3">Balance Sheet</h1>
                    <div class="btn-group" role="group">
                        <button type="button" class="btn btn-sm btn-outline-secondary py-0 px-2" style="font-size: 0.8em; height: 22px;" onclick="document.querySelectorAll('.detail-row').forEach(r => r.classList.remove('d-none')); document.querySelectorAll('.report-caret').forEach(i => {{ i.classList.remove('fa-caret-right'); i.classList.add('fa-caret-down'); }});">Expand All</button>
                        <button type="button" class="btn btn-sm btn-outline-secondary py-0 px-2" style="font-size: 0.8em; height: 22px;" onclick="document.querySelectorAll('.detail-row').forEach(r => r.classList.add('d-none')); document.querySelectorAll('.report-caret').forEach(i => {{ i.classList.remove('fa-caret-down'); i.classList.add('fa-caret-right'); }});">Collapse All</button>
                    </div>
                </div>
                <span class="text-muted fw-bold">As of {self.date_to.strftime('%d/%m/%Y')}</span>
            </div>

            <div style="overflow-x: auto; width: 100%;" class="pb-2">
                <div style="min-width: {min_layout_width}px;">

                    <div class="row border-bottom m-0 pb-2 align-items-center" style="font-size:0.9em; background-color:#fdfdfd;">
                        <div class="fw-bold" style="{style_name}">Account Structure</div>
                        {header_cols_html}
                    </div>

                    <div class="row fw-bold m-0 pt-3 pb-1 border-bottom border-2" style="font-size: 1.1em; color: #495057 !important; font-weight: 800 !important;">
                        <div class="col-12 p-0">ASSETS</div>
                    </div>
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.bank-cash-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Bank and Cash Accounts', sections['bank_cash']['bals'])}
                    </div>
                    {sections['bank_cash']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.receivables-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Receivables', sections['receivables']['bals'])}
                    </div>
                    {sections['receivables']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.current-assets-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Current Assets', sections['current_assets']['bals'])}
                    </div>
                    {sections['current_assets']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.prepayments-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Prepayments', sections['prepayments']['bals'])}
                    </div>
                    {sections['prepayments']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.fixed-assets-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Fixed Assets', sections['fixed_assets']['bals'])}
                    </div>
                    {sections['fixed_assets']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.non-current-assets-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Non-current Assets', sections['non_current_assets']['bals'])}
                    </div>
                    {sections['non_current_assets']['rows']}
                    
                    <div class="row fw-bold table-active border-top border-2 m-0 align-items-center" style="background-color: #f8f9fa !important; font-weight: 800 !important;">
                        {get_total_row_html('Total ASSETS', tot_ast, True)}
                    </div>

                    <div class="row fw-bold m-0 pt-4 pb-1 border-bottom border-2" style="font-size: 1.1em; color: #495057 !important; font-weight: 800 !important;">
                        <div class="col-12 p-0">LIABILITIES</div>
                    </div>
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.current-liab-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Current Liabilities', sections['current_liabilities']['bals'])}
                    </div>
                    {sections['current_liabilities']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.payables-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Payables', sections['payables']['bals'])}
                    </div>
                    {sections['payables']['rows']}
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.non-current-liab-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Non-current Liabilities', sections['non_current_liabilities']['bals'])}
                    </div>
                    {sections['non_current_liabilities']['rows']}
                    
                    <div class="row fw-bold table-active border-top border-2 m-0 align-items-center" style="background-color: #f8f9fa !important; font-weight: 800 !important;">
                        {get_total_row_html('Total LIABILITIES', tot_liab, True)}
                    </div>

                    <div class="row fw-bold m-0 pt-4 pb-1 border-bottom border-2" style="font-size: 1.1em; color: #495057 !important; font-weight: 800 !important;">
                        <div class="col-12 p-0">EQUITY</div>
                    </div>
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.unallocated-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Unallocated Earnings', tot_unallocated)}
                    </div>
                    {sections['unallocated_earnings_accounts']['rows']}
                    
                    <div class="row unallocated-row detail-row m-0 py-1 align-items-center">
                        <div class="ps-5 text-muted" style="font-size: 0.9em; {style_name}">Previous Years' Earnings (Retained)</div>
                        {retained_cells}
                    </div>
                    <div class="row unallocated-row detail-row m-0 py-1 align-items-center">
                        <div class="ps-5 text-muted" style="font-size: 0.9em; {style_name}">Current Year's unallocated Earnings</div>
                        {cye_cells}
                    </div>
                    
                    <div class="row fw-bold m-0 py-2 align-items-center" style="cursor: pointer;" onclick="document.querySelectorAll('.paid-capital-row').forEach(r => r.classList.toggle('d-none')); var i=this.querySelector('.report-caret'); i.classList.toggle('fa-caret-down'); i.classList.toggle('fa-caret-right');">
                        {get_header_html('Paid in Capital', sections['paid_in_capital']['bals'])}
                    </div>
                    {sections['paid_in_capital']['rows']}

                    <div class="row fw-bold table-active border-top border-2 m-0 align-items-center" style="background-color: #f8f9fa !important; font-weight: 800 !important;">
                        {get_total_row_html('Total EQUITY', tot_eq, True)}
                    </div>

                    <div style="height: 15px;"></div>

                    <div class="row fw-bold text-white bg-dark m-0 align-items-center" style="font-size: 1.05em; background-color:#212529 !important; font-weight: 800 !important;">
                        <div style="{style_name}" class="py-2 ps-2">TOTAL LIABILITIES AND EQUITY</div>
                        {total_liab_eq_cells}
                    </div>

                </div>
            </div>
        </div>
        """
        self.html_report = html
        return {
            'type': 'ir.actions.act_window',
            'name': 'Dynamic Balance Sheet',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'main', 
        }

    def action_export_excel(self):
        self.ensure_one()
        import io, base64, xlsxwriter
        from datetime import datetime
        from dateutil.relativedelta import relativedelta

        date_current = self.date_to
        
        # --- CRITICAL FIX: Determine exact number of periods without adding +1 ---
        if self.comparison_mode == 'last_year':
            num_periods = self.comparison_periods if self.comparison_periods > 0 else 1
        else:
            num_periods = 1
            
        dates = [date_current - relativedelta(years=i) for i in range(num_periods)]
        show_pct = (len(dates) == 2)
        # -------------------------------------------------------------------------

        # Fetch Balance Tables for all periods
        groups = {}
        for d in dates:
            domain = [('date', '<=', d), ('move_id.state', '=', 'posted')]
            groups[d] = self.env['account.move.line'].read_group(domain, ['balance', 'account_id'], ['account_id'], lazy=False)

        account_balances = {}
        for d in dates:
            for data in groups[d]:
                if data.get('account_id'):
                    acc_id = data['account_id'][0]
                    if acc_id not in account_balances:
                        account_balances[acc_id] = {dt: 0.0 for dt in dates}
                    account_balances[acc_id][d] = data['balance'] or 0.0

        accounts_mapped = {acc.id: acc for acc in self.env['account.account'].browse(list(account_balances.keys()))}

        sections = {
            'bank_cash': {'bals': {dt: 0.0 for dt in dates}, 'items': []}, 
            'receivables': {'bals': {dt: 0.0 for dt in dates}, 'items': []},
            'current_assets': {'bals': {dt: 0.0 for dt in dates}, 'items': []}, 
            'prepayments': {'bals': {dt: 0.0 for dt in dates}, 'items': []},
            'fixed_assets': {'bals': {dt: 0.0 for dt in dates}, 'items': []}, 
            'non_current_assets': {'bals': {dt: 0.0 for dt in dates}, 'items': []},
            'current_liabilities': {'bals': {dt: 0.0 for dt in dates}, 'items': []}, 
            'payables': {'bals': {dt: 0.0 for dt in dates}, 'items': []},
            'non_current_liabilities': {'bals': {dt: 0.0 for dt in dates}, 'items': []}, 
            'paid_in_capital': {'bals': {dt: 0.0 for dt in dates}, 'items': []},
            'unallocated_earnings_accounts': {'bals': {dt: 0.0 for dt in dates}, 'items': []},
        }

        for acc_id, bals in account_balances.items():
            account = accounts_mapped.get(acc_id)
            if not account: continue
            n, a_t = account.display_name, account.account_type
            
            sec_key = False
            sign = 1
            
            if a_t == 'asset_cash': sec_key = 'bank_cash'
            elif a_t == 'asset_receivable': sec_key = 'receivables'
            elif a_t == 'asset_current': sec_key = 'current_assets'
            elif a_t == 'asset_prepayments': sec_key = 'prepayments'
            elif a_t == 'asset_fixed': sec_key = 'fixed_assets'
            elif a_t == 'asset_non_current': sec_key = 'non_current_assets'
            elif a_t in ['liability_current', 'liability_credit_card']: sec_key = 'current_liabilities'; sign = -1
            elif a_t == 'liability_payable': sec_key = 'payables'; sign = -1
            elif a_t == 'liability_non_current': sec_key = 'non_current_liabilities'; sign = -1
            elif a_t == 'equity': sec_key = 'paid_in_capital'; sign = -1
            elif a_t == 'equity_unallocated': sec_key = 'unallocated_earnings_accounts'; sign = -1

            if sec_key:
                for d in dates:
                    sections[sec_key]['bals'][d] += bals[d] * sign
                sections[sec_key]['items'].append((n, bals, sign))

        # P&L Calculations per period
        p_l_types = ['income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost']
        curr_year_earns = {}
        ret_earns = {}
        
        for d in dates:
            f_start = datetime.strptime(f"{d.year}-01-01", "%Y-%m-%d").date()
            domain_p_l = [('account_id.account_type', 'in', p_l_types), ('date', '<=', d), ('move_id.state', '=', 'posted')]
            
            cye = self.env['account.move.line'].read_group([('date', '>=', f_start)] + domain_p_l, ['balance'], [])
            re = self.env['account.move.line'].read_group([('date', '<', f_start)] + domain_p_l, ['balance'], [])
            
            curr_year_earns[d] = -(cye[0]['balance'] or 0.0) if cye and cye[0].get('balance') else 0.0
            ret_earns[d] = -(re[0]['balance'] or 0.0) if re and re[0].get('balance') else 0.0

        # Totals Multi-Period Mapping
        tot_ast = {dt: sum(sections[k]['bals'][dt] for k in ['bank_cash', 'receivables', 'current_assets', 'prepayments', 'fixed_assets', 'non_current_assets']) for dt in dates}
        tot_liab = {dt: sum(sections[k]['bals'][dt] for k in ['current_liabilities', 'payables', 'non_current_liabilities']) for dt in dates}
        tot_unallocated = {dt: sections['unallocated_earnings_accounts']['bals'][dt] + ret_earns[dt] + curr_year_earns[dt] for dt in dates}
        tot_eq = {dt: tot_unallocated[dt] + sections['paid_in_capital']['bals'][dt] for dt in dates}

        # Excel Generation Sheet
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = workbook.add_worksheet('Balance Sheet')

        # Formats
        title_fmt = workbook.add_format({'bold': True, 'font_size': 14, 'font_color': '#004B87'})
        subtitle_fmt = workbook.add_format({'font_size': 10, 'italic': True, 'font_color': '#555555'})
        th_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'bg_color': '#F2F4F7', 'bottom': 1, 'align': 'right'})
        th_lbl_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'bg_color': '#F2F4F7', 'bottom': 1, 'align': 'left'})
        sec_fmt = workbook.add_format({'bold': True, 'font_size': 11, 'bg_color': '#E9ECEF', 'top': 1, 'bottom': 1})
        cat_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'bg_color': '#FAFAFA'})
        cat_num_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'bg_color': '#FAFAFA', 'num_format': '#,##0.00 "L.E"'})
        cat_pct_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'bg_color': '#FAFAFA', 'num_format': '+0.0%;-0.0%;0.0%'})
        acc_fmt = workbook.add_format({'font_size': 9, 'font_color': '#444444', 'indent': 1})
        acc_num_fmt = workbook.add_format({'font_size': 9, 'font_color': '#444444', 'num_format': '#,##0.00 "L.E"'})
        acc_pct_fmt = workbook.add_format({'font_size': 9, 'font_color': '#444444', 'num_format': '+0.0%;-0.0%;0.0%'})
        total_fmt = workbook.add_format({'bold': True, 'bg_color': '#F8F9FA', 'top': 1, 'bottom': 1})
        total_num_fmt = workbook.add_format({'bold': True, 'bg_color': '#F8F9FA', 'top': 1, 'bottom': 1, 'num_format': '#,##0.00 "L.E"'})
        total_pct_fmt = workbook.add_format({'bold': True, 'bg_color': '#F8F9FA', 'top': 1, 'bottom': 1, 'num_format': '+0.0%;-0.0%;0.0%'})
        gt_fmt = workbook.add_format({'bold': True, 'bg_color': '#212529', 'font_color': '#FFFFFF'})
        gt_num_fmt = workbook.add_format({'bold': True, 'bg_color': '#212529', 'font_color': '#FFFFFF', 'num_format': '#,##0.00 "L.E"'})

        # Column Widths Definitions
        ws.set_column(0, 0, 40)  # Structural Name Column
        for idx in range(1, len(dates) + 1):
            ws.set_column(idx, idx, 18)
        if show_pct:
            ws.set_column(3, 3, 10)

        ws.write('A1', 'Balance Sheet', title_fmt)
        ws.write('A2', f"As of {date_current.strftime('%d/%m/%Y')}", subtitle_fmt)

        ws.write(3, 0, 'Account Structure', th_lbl_fmt)
        for idx, d in enumerate(dates):
            lbl = str(d.year) if len(dates) > 1 else "Balance"
            ws.write(3, idx + 1, lbl, th_fmt)
        if show_pct:
            ws.write(3, 3, '%', th_fmt)

        row = 5

        def write_cat_block(label, key):
            nonlocal row
            ws.write(row, 0, label, cat_fmt)
            for idx, d in enumerate(dates):
                ws.write(row, idx + 1, sections[key]['bals'][d], cat_num_fmt)
            if show_pct:
                val1, val2 = sections[key]['bals'][dates[0]], sections[key]['bals'][dates[1]]
                if val2: ws.write(row, 3, (val1 - val2) / abs(val2), cat_pct_fmt)
            row += 1
            
            for name, bals_dict, sign in sections[key]['items']:
                ws.write(row, 0, name, acc_fmt)
                for idx, d in enumerate(dates):
                    ws.write(row, idx + 1, bals_dict[d] * sign, acc_num_fmt)
                if show_pct:
                    v1, v2 = bals_dict[dates[0]] * sign, bals_dict[dates[1]] * sign
                    if v2: ws.write(row, 3, (v1 - v2) / abs(v2), acc_pct_fmt)
                row += 1

        def write_total(label, totals_dict):
            nonlocal row
            ws.write(row, 0, label, total_fmt)
            for idx, d in enumerate(dates):
                ws.write(row, idx + 1, totals_dict[d], total_num_fmt)
            if show_pct:
                v1, v2 = totals_dict[dates[0]], totals_dict[dates[1]]
                if v2: ws.write(row, 3, (v1 - v2) / abs(v2), total_pct_fmt)
            row += 2

        # Draw Sections Dynamically
        ws.write(row, 0, 'ASSETS', sec_fmt); ws.write(row, 1, '', sec_fmt); row += 1
        write_cat_block('Bank and Cash Accounts', 'bank_cash')
        write_cat_block('Receivables', 'receivables')
        write_cat_block('Current Assets', 'current_assets')
        write_cat_block('Prepayments', 'prepayments')
        write_cat_block('Fixed Assets', 'fixed_assets')
        write_cat_block('Non-current Assets', 'non_current_assets')
        write_total('Total ASSETS', tot_ast)

        ws.write(row, 0, 'LIABILITIES', sec_fmt); ws.write(row, 1, '', sec_fmt); row += 1
        write_cat_block('Current Liabilities', 'current_liabilities')
        write_cat_block('Payables', 'payables')
        write_cat_block('Non-current Liabilities', 'non_current_liabilities')
        write_total('Total LIABILITIES', tot_liab)

        ws.write(row, 0, 'EQUITY', sec_fmt); ws.write(row, 1, '', sec_fmt); row += 1
        
        # Unallocated Earnings Main Category Row
        ws.write(row, 0, 'Unallocated Earnings', cat_fmt)
        for idx, d in enumerate(dates):
            ws.write(row, idx + 1, tot_unallocated[d], cat_num_fmt)
        if show_pct:
            v1, v2 = tot_unallocated[dates[0]], tot_unallocated[dates[1]]
            if v2: ws.write(row, 3, (v1 - v2) / abs(v2), cat_pct_fmt)
        row += 1
        
        # Sub items under unallocated earnings
        for name, bals_dict, sign in sections['unallocated_earnings_accounts']['items']:
            ws.write(row, 0, name, acc_fmt)
            for idx, d in enumerate(dates):
                ws.write(row, idx + 1, bals_dict[d] * sign, acc_num_fmt)
            if show_pct:
                v1, v2 = bals_dict[dates[0]] * sign, bals_dict[dates[1]] * sign
                if v2: ws.write(row, 3, (v1 - v2) / abs(v2), acc_pct_fmt)
            row += 1
            
        ws.write(row, 0, "Previous Years' Earnings (Retained)", acc_fmt)
        for idx, d in enumerate(dates):
            ws.write(row, idx + 1, ret_earns[d], acc_num_fmt)
        if show_pct:
            v1, v2 = ret_earns[dates[0]], ret_earns[dates[1]]
            if v2: ws.write(row, 3, (v1 - v2) / abs(v2), acc_pct_fmt)
        row += 1
        
        ws.write(row, 0, "Current Year's unallocated Earnings", acc_fmt)
        for idx, d in enumerate(dates):
            ws.write(row, idx + 1, curr_year_earns[d], acc_num_fmt)
        if show_pct:
            v1, v2 = curr_year_earns[dates[0]], curr_year_earns[dates[1]]
            if v2: ws.write(row, 3, (v1 - v2) / abs(v2), acc_pct_fmt)
        row += 1

        write_cat_block('Paid in Capital', 'paid_in_capital')
        write_total('Total EQUITY', tot_eq)

        # Grand Total Layout
        ws.write(row, 0, 'TOTAL LIABILITIES AND EQUITY', gt_fmt)
        for idx, d in enumerate(dates):
            ws.write(row, idx + 1, tot_liab[d] + tot_eq[d], gt_num_fmt)
        if show_pct:
            ws.write(row, 3, '', gt_fmt)

        workbook.close()
        output.seek(0)
        self.write({
            'excel_file': base64.b64encode(output.read()),
            'excel_filename': f"Balance_Sheet_Comparison_{self.date_to.strftime('%Y%m%d')}.xlsx"
        })
        output.close()

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model={self._name}&id={self.id}&field=excel_file&filename_field=excel_filename&download=true',
            'target': 'self',
        }