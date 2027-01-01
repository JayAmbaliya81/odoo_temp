from odoo import api, fields, models


class AgriMaintenanceCost(models.Model):
    _name = 'agri.maintenance.cost'
    _description = 'Agriculture Machine Maintenance Cost'
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Maintenance Reference',
        required=True
    )

    machine_id = fields.Many2one(
        'fleet.vehicle',
        string='Machine',
        required=True
    )

    date = fields.Date(
        string='Maintenance Date',
        required=True,
        default=fields.Date.context_today
    )

    description = fields.Text(string='Description')

    cost = fields.Monetary(
        string='Maintenance Cost',
        required=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        required=True,
        default=lambda self: self.env.company.currency_id
    )

    @api.constrains('cost')
    def _check_cost(self):
        for rec in self:
            if rec.cost < 0:
                from odoo.exceptions import ValidationError
                raise ValidationError(
                    'Maintenance cost cannot be negative.'
                )


class AgriOwnerDashboard(models.TransientModel):
    _name = 'agri.owner.dashboard'
    _description = 'Agriculture Owner Dashboard'

    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id
    )

    total_income = fields.Monetary(
        string='Total Income',
        compute='_compute_dashboard',
        currency_field='currency_id'
    )

    diesel_expenses = fields.Monetary(
        string='Diesel Expenses',
        compute='_compute_dashboard',
        currency_field='currency_id'
    )

    maintenance_expenses = fields.Monetary(
        string='Maintenance Expenses',
        compute='_compute_dashboard',
        currency_field='currency_id'
    )

    total_expenses = fields.Monetary(
        string='Total Expenses',
        compute='_compute_dashboard',
        currency_field='currency_id'
    )

    net_income = fields.Monetary(
        string='Net Income',
        compute='_compute_dashboard',
        currency_field='currency_id'
    )

    pending_dues = fields.Monetary(
        string='Pending Farmer Dues',
        compute='_compute_dashboard',
        currency_field='currency_id'
    )

    total_engine_hours = fields.Float(
        string='Total Engine Hours',
        compute='_compute_dashboard'
    )

    billable_hours = fields.Float(
        string='Billable Hours',
        compute='_compute_dashboard'
    )

    downtime_hours = fields.Float(
        string='Downtime Hours',
        compute='_compute_dashboard'
    )

    utilization_percent = fields.Float(
        string='Machine Utilization (%)',
        compute='_compute_dashboard'
    )

    @api.depends_context('uid', 'company')
    def _compute_dashboard(self):
        for rec in self:
            company = self.env.company
            currency = company.currency_id

            invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('company_id', '=', company.id),
            ])

            diesel_logs = self.env['agri.diesel.log'].search([])

            maintenance_logs = self.env['agri.maintenance.cost'].search([])

            jobs = self.env['agri.job.log'].search([
                ('state', '=', 'completed')
            ])

            khata_entries = self.env['agri.khata.entry'].search([])

            income = sum(
                invoice.amount_untaxed_signed
                for invoice in invoices
            )

            diesel = sum(diesel_logs.mapped('cost'))

            maintenance = sum(
                maintenance_logs.mapped('cost')
            )

            charges = sum(
                khata_entries.filtered(
                    lambda entry: entry.entry_type == 'charge'
                ).mapped('amount')
            )

            payments = sum(
                khata_entries.filtered(
                    lambda entry: entry.entry_type == 'payment'
                ).mapped('amount')
            )

            engine_hours = sum(
                jobs.mapped('total_engine_hours')
            )

            working_hours = sum(
                jobs.mapped('billable_hours')
            )

            downtime = max(
                0.0,
                engine_hours - working_hours
            )

            expenses = diesel + maintenance

            rec.currency_id = currency
            rec.total_income = income
            rec.diesel_expenses = diesel
            rec.maintenance_expenses = maintenance
            rec.total_expenses = expenses
            rec.net_income = income - expenses
            rec.pending_dues = max(0.0, charges - payments)

            rec.total_engine_hours = engine_hours
            rec.billable_hours = working_hours
            rec.downtime_hours = downtime

            rec.utilization_percent = (
                working_hours / engine_hours * 100
                if engine_hours > 0 else 0.0
            )

    def action_view_farmer_dues(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Farmer Khata and Pending Dues',
            'res_model': 'agri.khata.entry',
            'view_mode': 'list,form',
            'domain': [('entry_type', '=', 'charge')],
            'context': {},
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
