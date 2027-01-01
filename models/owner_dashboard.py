import base64
import csv
import io
from datetime import timedelta

from odoo import api, fields, models, tools
from odoo.exceptions import ValidationError


class AgriMaintenanceCost(models.Model):
    _name = 'agri.maintenance.cost'
    _description = 'Agriculture Machine Maintenance Cost'
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Maintenance Reference',
        required=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    machine_id = fields.Many2one(
        'fleet.vehicle',
        string='Machine',
        required=True,
    )
    date = fields.Date(
        string='Maintenance Date',
        required=True,
        default=fields.Date.context_today,
    )
    description = fields.Text(string='Description')
    cost = fields.Monetary(
        string='Maintenance Cost',
        required=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )

    @api.constrains('cost')
    def _check_cost(self):
        for rec in self:
            if rec.cost < 0:
                raise ValidationError('Maintenance cost cannot be negative.')


class AgriMachineAnalytics(models.Model):
    _name = 'agri.machine.analytics'
    _description = 'Machine Income, Cost & Utilization Analytics'
    _auto = False
    _order = 'date desc, machine_id'

    date = fields.Date(string='Date', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    machine_id = fields.Many2one('fleet.vehicle', string='Machine', readonly=True)
    entry_type = fields.Selection(
        [
            ('income', 'Income'),
            ('diesel', 'Diesel Cost'),
            ('maintenance', 'Maintenance Cost'),
            ('utilization', 'Machine Utilization'),
        ],
        string='Metric Type',
        readonly=True,
    )
    income = fields.Float(string='Income', readonly=True)
    diesel_cost = fields.Float(string='Diesel Cost', readonly=True)
    maintenance_cost = fields.Float(string='Maintenance Cost', readonly=True)
    running_cost = fields.Float(string='Running Cost', readonly=True)
    net_profit = fields.Float(string='Net Profit', readonly=True)
    engine_hours = fields.Float(string='Total Engine Hours', readonly=True)
    billable_hours = fields.Float(string='Billable Hours', readonly=True)
    idle_hours = fields.Float(string='Idle / Downtime Hours', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    ROW_NUMBER() OVER () AS id,
                    combined.date,
                    combined.company_id,
                    combined.machine_id,
                    combined.entry_type,
                    combined.income,
                    combined.diesel_cost,
                    combined.maintenance_cost,
                    (combined.diesel_cost + combined.maintenance_cost) AS running_cost,
                    (combined.income - combined.diesel_cost - combined.maintenance_cost) AS net_profit,
                    combined.engine_hours,
                    combined.billable_hours,
                    combined.idle_hours
                FROM (
                    SELECT
                        COALESCE(m.invoice_date, m.date) AS date,
                        m.company_id AS company_id,
                        j.machine_id AS machine_id,
                        'income'::varchar AS entry_type,
                        m.amount_untaxed_signed::double precision AS income,
                        0.0::double precision AS diesel_cost,
                        0.0::double precision AS maintenance_cost,
                        0.0::double precision AS engine_hours,
                        0.0::double precision AS billable_hours,
                        0.0::double precision AS idle_hours
                    FROM account_move m
                    JOIN agri_job_log j ON j.id = m.agri_job_log_id
                    WHERE m.move_type = 'out_invoice'
                      AND m.state = 'posted'

                    UNION ALL

                    SELECT
                        d.date AS date,
                        d.company_id AS company_id,
                        d.machine_id AS machine_id,
                        'diesel'::varchar AS entry_type,
                        0.0::double precision AS income,
                        d.cost::double precision AS diesel_cost,
                        0.0::double precision AS maintenance_cost,
                        0.0::double precision AS engine_hours,
                        0.0::double precision AS billable_hours,
                        0.0::double precision AS idle_hours
                    FROM agri_diesel_log d

                    UNION ALL

                    SELECT
                        mc.date AS date,
                        mc.company_id AS company_id,
                        mc.machine_id AS machine_id,
                        'maintenance'::varchar AS entry_type,
                        0.0::double precision AS income,
                        0.0::double precision AS diesel_cost,
                        mc.cost::double precision AS maintenance_cost,
                        0.0::double precision AS engine_hours,
                        0.0::double precision AS billable_hours,
                        0.0::double precision AS idle_hours
                    FROM agri_maintenance_cost mc

                    UNION ALL

                    SELECT
                        jl.work_date AS date,
                        jl.company_id AS company_id,
                        jl.machine_id AS machine_id,
                        'utilization'::varchar AS entry_type,
                        0.0::double precision AS income,
                        0.0::double precision AS diesel_cost,
                        0.0::double precision AS maintenance_cost,
                        jl.total_engine_hours::double precision AS engine_hours,
                        jl.billable_hours::double precision AS billable_hours,
                        GREATEST(0.0, jl.total_engine_hours - jl.billable_hours)::double precision AS idle_hours
                    FROM agri_job_log jl
                    WHERE jl.state = 'completed'
                ) AS combined
            )
        """)


class AgriOwnerDashboard(models.TransientModel):
    _name = 'agri.owner.dashboard'
    _description = 'Agriculture Owner Dashboard'

    period = fields.Selection(
        [
            ('all', 'All Time'),
            ('today', 'Today'),
            ('week', 'This Week (Last 7 Days)'),
            ('season', 'This Season (Last 120 Days)'),
        ],
        string='Period',
        default='all',
        required=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id,
    )
    total_income = fields.Monetary(
        string='Total Income',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    diesel_expenses = fields.Monetary(
        string='Diesel Expenses',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    maintenance_expenses = fields.Monetary(
        string='Maintenance Expenses',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    total_expenses = fields.Monetary(
        string='Total Expenses',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    net_income = fields.Monetary(
        string='Net Income',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    pending_dues = fields.Monetary(
        string='Pending Farmer Dues',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    total_subsidy_pending = fields.Monetary(
        string='Pending Subsidy Claims',
        compute='_compute_dashboard',
        currency_field='currency_id',
    )
    total_engine_hours = fields.Float(
        string='Total Engine Hours',
        compute='_compute_dashboard',
    )
    billable_hours = fields.Float(
        string='Billable Hours',
        compute='_compute_dashboard',
    )
    downtime_hours = fields.Float(
        string='Idle / Downtime Hours',
        compute='_compute_dashboard',
    )
    utilization_percent = fields.Float(
        string='Machine Utilization (%)',
        compute='_compute_dashboard',
    )

    def _get_date_from(self):
        today = fields.Date.context_today(self)
        if self.period == 'today':
            return today
        if self.period == 'week':
            return today - timedelta(days=7)
        if self.period == 'season':
            return today - timedelta(days=120)
        return False

    @api.depends('period')
    @api.depends_context('uid', 'company')
    def _compute_dashboard(self):
        for rec in self:
            company = self.env.company
            currency = company.currency_id
            date_from = rec._get_date_from()

            inv_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('company_id', '=', company.id),
            ]
            diesel_domain = [('company_id', 'in', [False, company.id])]
            maint_domain = [('company_id', 'in', [False, company.id])]
            job_domain = [('state', '=', 'completed'), ('company_id', 'in', [False, company.id])]
            khata_domain = [('company_id', 'in', [False, company.id])]

            if date_from:
                inv_domain.append(('invoice_date', '>=', date_from))
                diesel_domain.append(('date', '>=', date_from))
                maint_domain.append(('date', '>=', date_from))
                job_domain.append(('work_date', '>=', date_from))
                khata_domain.append(('entry_date', '>=', date_from))

            invoices = self.env['account.move'].search(inv_domain)
            diesel_logs = self.env['agri.diesel.log'].search(diesel_domain)
            maintenance_logs = self.env['agri.maintenance.cost'].search(maint_domain)
            jobs = self.env['agri.job.log'].search(job_domain)
            khata_entries = self.env['agri.khata.entry'].search(khata_domain)
            subsidies = self.env['agri.subsidy.claim'].search([
                ('company_id', 'in', [False, company.id]),
                ('status', '!=', 'rejected'),
            ])

            income = sum(inv.amount_untaxed_signed for inv in invoices)
            diesel = sum(diesel_logs.mapped('cost'))
            maintenance = sum(maintenance_logs.mapped('cost'))
            charges = sum(khata_entries.filtered(lambda e: e.entry_type == 'charge').mapped('amount'))
            payments = sum(khata_entries.filtered(lambda e: e.entry_type == 'payment').mapped('amount'))
            engine_hours = sum(jobs.mapped('total_engine_hours'))
            working_hours = sum(jobs.mapped('billable_hours'))
            downtime = max(0.0, engine_hours - working_hours)
            expenses = diesel + maintenance

            rec.currency_id = currency
            rec.total_income = income
            rec.diesel_expenses = diesel
            rec.maintenance_expenses = maintenance
            rec.total_expenses = expenses
            rec.net_income = income - expenses
            rec.pending_dues = max(0.0, charges - payments)
            rec.total_subsidy_pending = sum(subsidies.mapped('pending_amount'))
            rec.total_engine_hours = engine_hours
            rec.billable_hours = working_hours
            rec.downtime_hours = downtime
            rec.utilization_percent = round((working_hours / engine_hours * 100.0) if engine_hours > 0 else 0.0, 2)

    def action_view_income_vs_cost(self):
        return self.env['ir.actions.actions']._for_xml_id('odoo_temp.action_agri_machine_income_cost')

    def action_view_utilization(self):
        return self.env['ir.actions.actions']._for_xml_id('odoo_temp.action_agri_machine_utilization')

    def action_view_farmer_dues(self):
        return self.env['ir.actions.actions']._for_xml_id('odoo_temp.action_agri_khata_dues')

    def action_view_overdue_invoices(self):
        today = fields.Date.context_today(self)
        return {
            'type': 'ir.actions.act_window',
            'name': 'Overdue Farmer Invoices',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ('not_paid', 'partial')),
                ('invoice_date_due', '<', today),
            ],
        }

    def action_view_jobs(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Completed Machine Jobs',
            'res_model': 'agri.job.log',
            'view_mode': 'list,form',
            'domain': [('state', '=', 'completed')],
        }

    def action_view_diesel(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Diesel Expenses',
            'res_model': 'agri.diesel.log',
            'view_mode': 'list,form',
        }

    def action_view_maintenance(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Maintenance Expenses',
            'res_model': 'agri.maintenance.cost',
            'view_mode': 'list,form',
        }

    def action_view_subsidies(self):
        return self.env['ir.actions.actions']._for_xml_id('odoo_temp.action_agri_subsidy')

    def action_export_pdf(self):
        self.ensure_one()
        return self.env.ref('odoo_temp.action_report_owner_dashboard').report_action(self)

    def _get_machine_summary_rows(self):
        self.ensure_one()
        domain = [('company_id', 'in', [False, self.env.company.id])]
        date_from = self._get_date_from()
        if date_from:
            domain.append(('date', '>=', date_from))
        grouped = self.env['agri.machine.analytics']._read_group(
            domain,
            ['machine_id'],
            ['income:sum', 'diesel_cost:sum', 'maintenance_cost:sum',
             'running_cost:sum', 'net_profit:sum',
             'engine_hours:sum', 'billable_hours:sum', 'idle_hours:sum'],
        )
        rows = []
        for machine, income, diesel, maint, running, profit, engine_h, bill_h, idle_h in grouped:
            rows.append({
                'machine': machine.display_name if machine else 'Unassigned',
                'income': income or 0.0,
                'diesel_cost': diesel or 0.0,
                'maintenance_cost': maint or 0.0,
                'running_cost': running or 0.0,
                'net_profit': profit or 0.0,
                'engine_hours': engine_h or 0.0,
                'billable_hours': bill_h or 0.0,
                'idle_hours': idle_h or 0.0,
            })
        return rows

    def action_export_excel(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        machine_rows = self._get_machine_summary_rows()
        khata_domain = [('company_id', 'in', [False, self.env.company.id])]
        date_from = self._get_date_from()
        if date_from:
            khata_domain.append(('entry_date', '>=', date_from))
        khata_groups = self.env['agri.khata.entry']._read_group(
            khata_domain,
            ['village_id', 'farmer_id'],
            ['signed_amount:sum'],
        )
        subsidies = self.env['agri.subsidy.claim'].search([
            ('company_id', 'in', [False, self.env.company.id]),
        ])

        try:
            import xlsxwriter
        except ImportError:
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(['Dharti Agri Rentals - Owner Report', str(today), f'Period: {self.period}'])
            writer.writerow([])
            writer.writerow(['KPI', 'Value'])
            writer.writerow(['Total Income', self.total_income])
            writer.writerow(['Diesel Expenses', self.diesel_expenses])
            writer.writerow(['Maintenance Expenses', self.maintenance_expenses])
            writer.writerow(['Total Expenses', self.total_expenses])
            writer.writerow(['Net Income', self.net_income])
            writer.writerow(['Pending Farmer Dues', self.pending_dues])
            writer.writerow(['Pending Subsidy Claims', self.total_subsidy_pending])
            writer.writerow(['Total Engine Hours', self.total_engine_hours])
            writer.writerow(['Billable Hours', self.billable_hours])
            writer.writerow(['Idle / Downtime Hours', self.downtime_hours])
            writer.writerow(['Utilization (%)', self.utilization_percent])
            writer.writerow([])
            writer.writerow(['Machine', 'Income', 'Diesel Cost', 'Maintenance Cost', 'Running Cost', 'Net Profit', 'Engine Hours', 'Billable Hours', 'Idle Hours'])
            for r in machine_rows:
                writer.writerow([r['machine'], r['income'], r['diesel_cost'], r['maintenance_cost'],
                                 r['running_cost'], r['net_profit'], r['engine_hours'], r['billable_hours'], r['idle_hours']])
            writer.writerow([])
            writer.writerow(['Village', 'Farmer', 'Net Pending Dues'])
            for village, farmer, net in khata_groups:
                writer.writerow([village.display_name if village else '', farmer.display_name if farmer else '', net or 0.0])
            data = buf.getvalue().encode('utf-8')
            filename = f'owner_dashboard_{today}.csv'
            mimetype = 'text/csv'
        else:
            buf = io.BytesIO()
            wb = xlsxwriter.Workbook(buf, {'in_memory': True})
            bold = wb.add_format({'bold': True})
            header_fmt = wb.add_format({'bold': True, 'bg_color': '#D9E1F2', 'border': 1})

            ws1 = wb.add_worksheet('Owner Summary')
            ws1.write(0, 0, 'Dharti Agri Rentals - Owner Report', bold)
            ws1.write(1, 0, f'Date: {today} | Period: {self.period}')
            kpis = [
                ('Total Income', self.total_income),
                ('Diesel Expenses', self.diesel_expenses),
                ('Maintenance Expenses', self.maintenance_expenses),
                ('Total Expenses', self.total_expenses),
                ('Net Income', self.net_income),
                ('Pending Farmer Dues', self.pending_dues),
                ('Pending Subsidy Claims', self.total_subsidy_pending),
                ('Total Engine Hours', self.total_engine_hours),
                ('Billable Hours', self.billable_hours),
                ('Idle / Downtime Hours', self.downtime_hours),
                ('Utilization (%)', self.utilization_percent),
            ]
            ws1.write(3, 0, 'KPI', header_fmt)
            ws1.write(3, 1, 'Value', header_fmt)
            for idx, (label, val) in enumerate(kpis, start=4):
                ws1.write(idx, 0, label)
                ws1.write(idx, 1, val)

            ws2 = wb.add_worksheet('Machine Analytics')
            headers = ['Machine', 'Income', 'Diesel Cost', 'Maintenance Cost', 'Running Cost',
                       'Net Profit', 'Engine Hours', 'Billable Hours', 'Idle Hours']
            for col, h in enumerate(headers):
                ws2.write(0, col, h, header_fmt)
            for row_idx, r in enumerate(machine_rows, start=1):
                ws2.write(row_idx, 0, r['machine'])
                ws2.write(row_idx, 1, r['income'])
                ws2.write(row_idx, 2, r['diesel_cost'])
                ws2.write(row_idx, 3, r['maintenance_cost'])
                ws2.write(row_idx, 4, r['running_cost'])
                ws2.write(row_idx, 5, r['net_profit'])
                ws2.write(row_idx, 6, r['engine_hours'])
                ws2.write(row_idx, 7, r['billable_hours'])
                ws2.write(row_idx, 8, r['idle_hours'])

            ws3 = wb.add_worksheet('Pending Dues')
            for col, h in enumerate(['Village', 'Farmer', 'Net Pending Dues']):
                ws3.write(0, col, h, header_fmt)
            for row_idx, (village, farmer, net) in enumerate(khata_groups, start=1):
                ws3.write(row_idx, 0, village.display_name if village else '')
                ws3.write(row_idx, 1, farmer.display_name if farmer else '')
                ws3.write(row_idx, 2, net or 0.0)

            ws4 = wb.add_worksheet('Subsidy Claims')
            sub_headers = ['Reference', 'Machine', 'Govt. Ref', 'Machine Cost', 'Subsidy %',
                           'Claim Amount', 'Received', 'Pending', 'Status', 'Submission Date']
            for col, h in enumerate(sub_headers):
                ws4.write(0, col, h, header_fmt)
            for row_idx, s in enumerate(subsidies, start=1):
                ws4.write(row_idx, 0, s.name)
                ws4.write(row_idx, 1, s.machine_name)
                ws4.write(row_idx, 2, s.government_reference or '')
                ws4.write(row_idx, 3, s.total_machine_cost)
                ws4.write(row_idx, 4, s.subsidy_percentage)
                ws4.write(row_idx, 5, s.claim_amount)
                ws4.write(row_idx, 6, s.received_amount)
                ws4.write(row_idx, 7, s.pending_amount)
                ws4.write(row_idx, 8, s.status)
                ws4.write(row_idx, 9, str(s.submission_date or ''))

            wb.close()
            data = buf.getvalue()
            filename = f'owner_dashboard_{today}.xlsx'
            mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'datas': base64.b64encode(data),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': mimetype,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
