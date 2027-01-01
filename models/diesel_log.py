from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AgriDieselLog(models.Model):
    _name = 'agri.diesel.log'
    _description = 'Diesel Log'
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    date = fields.Date(string='Date', required=True, default=fields.Date.context_today)
    machine_id = fields.Many2one('fleet.vehicle', string='Machine / Tractor', required=True)
    job_log_id = fields.Many2one('agri.job.log', string='Field Job Log', ondelete='set null')
    liters = fields.Float(string='Liters', required=True, default=0.0)
    cost = fields.Float(string='Cost', default=0.0)
    hour_meter_reading = fields.Float(string='Hour Meter Reading', default=0.0)
    notes = fields.Text(string='Notes')

    @api.onchange('job_log_id')
    def _onchange_job_log_id(self):
        if self.job_log_id and not self.machine_id:
            self.machine_id = self.job_log_id.machine_id

    @api.constrains('liters', 'cost', 'hour_meter_reading')
    def _check_non_negative(self):
        for rec in self:
            if rec.liters < 0 or rec.cost < 0 or rec.hour_meter_reading < 0:
                raise ValidationError(_('Liters, cost, and hour meter reading cannot be negative.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agri.diesel.log') or 'New'
        return super().create(vals_list)
