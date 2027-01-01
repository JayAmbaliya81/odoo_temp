from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AgriJobLog(models.Model):
    _name = 'agri.job.log'
    _description = 'Field Job Log'
    _order = 'work_date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )
    farmer_id = fields.Many2one('res.partner', string='Farmer', required=True)
    machine_id = fields.Many2one('fleet.vehicle', string='Machine / Tractor', required=True)
    operator_id = fields.Many2one('hr.employee', string='Operator', required=True)
    work_date = fields.Date(string='Work Date', required=True, default=fields.Date.context_today)
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('in_progress', 'In Progress'),
            ('completed', 'Completed'),
        ],
        string='Status',
        default='draft',
        required=True,
    )

    start_hour_meter = fields.Float(string='Start Hour Meter', default=0.0)
    end_hour_meter = fields.Float(string='End Hour Meter', default=0.0)
    downtime_hours = fields.Float(string='Downtime Hours', default=0.0)
    total_engine_hours = fields.Float(
        string='Total Engine Hours',
        compute='_compute_hours',
        store=True,
    )
    billable_hours = fields.Float(
        string='Billable Hours',
        compute='_compute_hours',
        store=True,
    )
    area_covered_acres = fields.Float(string='Area Covered (Acres)', default=0.0)

    field_photo = fields.Binary(string='Field Photo', attachment=True)
    farmer_confirmed = fields.Boolean(string='Farmer Confirmed', default=False)
    notes = fields.Text(string='Notes')
    diesel_log_ids = fields.One2many('agri.diesel.log', 'job_log_id', string='Diesel Logs')

    @api.depends('start_hour_meter', 'end_hour_meter', 'downtime_hours')
    def _compute_hours(self):
        for rec in self:
            total = rec.end_hour_meter - rec.start_hour_meter
            rec.total_engine_hours = total
            rec.billable_hours = total - rec.downtime_hours

    @api.constrains('start_hour_meter', 'end_hour_meter', 'downtime_hours')
    def _check_hours(self):
        for rec in self:
            if rec.end_hour_meter < rec.start_hour_meter:
                raise ValidationError(_('End hour meter cannot be less than start hour meter.'))
            total = rec.end_hour_meter - rec.start_hour_meter
            if rec.downtime_hours < 0 or rec.downtime_hours > total:
                raise ValidationError(_('Downtime hours must be between 0 and total engine hours.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agri.job.log') or 'New'
        return super().create(vals_list)

    def action_start_job(self):
        self.write({'state': 'in_progress'})

    def action_complete_job(self):
        self.write({'state': 'completed'})
