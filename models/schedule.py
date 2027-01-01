from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
from .machine import serialize_dispatch

SERVICES = [('rotavator', 'Tractor + Rotavator'), ('seed_drill', 'Seed Drill'),
            ('combine', 'Combine Harvester'), ('straw_reaper', 'Straw Reaper')]
RESERVED = ['planned', 'in_progress', 'done']


class Schedule(models.Model):
    _name = 'agri.schedule'
    _description = 'Agricultural Booking and Dispatch Slot'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'booking_at, id'
    _check_company_auto = True

    name = fields.Char(required=True, default='New booking', tracking=True)
    booking_ids = fields.One2many('dharti.booking', 'dispatch_id', readonly=True, copy=False)
    booking_id = fields.Many2one('dharti.booking', compute='_compute_booking', string='Booking Desk')

    preferred_datetime = fields.Datetime(compute='_compute_booking', string='Requested Time')
    external_booking_ref = fields.Char(string='External booking reference', index=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company)
    farmer_id = fields.Many2one('res.partner', required=True, check_company=True, tracking=True)
    village_id = fields.Many2one('dharti.village', required=True, tracking=True)
    field_name = fields.Char(string='Field / plot reference')
    acres = fields.Float(string='Field acres')
    service = fields.Selection(SERVICES, required=True, tracking=True)
    booking_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True, copy=False, index=True)
    machine_id = fields.Many2one('agri.equipment', string='Primary machine / tractor', check_company=True, tracking=True, ondelete='restrict')
    implement_id = fields.Many2one('agri.equipment', string='Implement', check_company=True, tracking=True, ondelete='restrict')
    operator_id = fields.Many2one('hr.employee', check_company=True, tracking=True, ondelete='restrict')
    start_at = fields.Datetime(string='Slot start', tracking=True, index=True)
    end_at = fields.Datetime(string='Slot end', tracking=True, index=True)
    travel_buffer = fields.Integer(string='Inter-village buffer (minutes)', default=45, required=True,
                                  help='Applied between jobs sharing a machine, implement or operator, only for different villages.')
    state = fields.Selection([('queued', 'Queued'), ('planned', 'Scheduled'), ('in_progress', 'In Progress'),
        ('rain', 'Rain Delayed'), ('blocked', 'Blocked / Breakdown'), ('done', 'Completed'), ('cancelled', 'Cancelled')],
        default='queued', required=True, tracking=True, index=True, copy=False)
    group_booking = fields.Boolean(tracking=True)
    priority = fields.Boolean(tracking=True)
    priority_reason = fields.Char(tracking=True)
    rain_delayed = fields.Boolean(copy=False, tracking=True)
    block_reason = fields.Char(copy=False, tracking=True)
    farmer_notice_pending = fields.Boolean(string='Farmer must be contacted', copy=False, tracking=True)
    queue_tags = fields.Char(compute='_compute_tags')
    meter_start = fields.Float(string='Start engine meter', digits=(12, 2), copy=False)
    meter_end = fields.Float(string='End engine meter', digits=(12, 2), copy=False)
    meter_recorded = fields.Boolean(string='Meter readings confirmed', copy=False)
    engine_hours_used = fields.Float(compute='_compute_hours', store=True)
    parent_harvest_id = fields.Many2one('agri.schedule', string='Original combine booking', copy=False, ondelete='restrict', check_company=True)
    followup_ids = fields.One2many('agri.schedule', 'parent_harvest_id')
    followup_count = fields.Integer(compute='_compute_followup_count')
    _unique_followup = models.Constraint('UNIQUE(parent_harvest_id)', 'A straw reaper follow-up already exists for this harvest.')
    _valid_buffer = models.Constraint('CHECK(travel_buffer >= 0 AND travel_buffer <= 180)', 'Travel buffer must be between 0 and 180 minutes.')
    _nonnegative_acres = models.Constraint('CHECK(acres >= 0)', 'Acres cannot be negative.')

    @api.depends('booking_ids.preferred_datetime')
    def _compute_booking(self):
        for job in self:
            job.booking_id = job.booking_ids[:1]
            job.preferred_datetime = job.booking_id.preferred_datetime

    @api.depends('group_booking', 'priority', 'rain_delayed', 'state')
    def _compute_tags(self):
        for r in self:
            r.queue_tags = ' | '.join(label for flag, label in [
                (r.group_booking, 'Group Booking'), (r.rain_delayed, 'Rain Delayed'),
                (r.priority, 'Priority'), (r.state == 'blocked', 'Blocked')] if flag)

    @api.depends('meter_start', 'meter_end', 'meter_recorded')
    def _compute_hours(self):
        for r in self:
            r.engine_hours_used = max(0, r.meter_end - r.meter_start) if r.meter_recorded else 0

    @api.depends('followup_ids')
    def _compute_followup_count(self):
        for r in self:
            r.followup_count = len(r.followup_ids)

    @api.model_create_multi
    def create(self, vals_list):
        serialize_dispatch(self.env)
        records = super().create(vals_list)
        if any(job.state in ('done', 'in_progress') for job in records):
            raise UserError(_('Create a queued or planned booking first.'))
        records._check_slot()
        return records

    def write(self, vals):
        serialize_dispatch(self.env)
        if 'booking_ids' in vals:
            raise UserError(_('Link dispatch jobs from the Booking Desk.'))
        snapshot = {'company_id', 'farmer_id', 'village_id', 'field_name', 'acres',
                    'service', 'group_booking', 'external_booking_ref', 'parent_harvest_id'}
        if snapshot.intersection(vals) and self.mapped('booking_ids'):
            raise UserError(_('Change booking details through the Booking Desk.'))
        if 'state' in vals and any(job.state == 'cancelled' for job in self):
            raise UserError(_('Cancelled jobs cannot be reopened.'))
        if vals.get('state') == 'cancelled' and any(job.state == 'in_progress' for job in self):
            raise UserError(_('Cannot cancel an in-progress job.'))
        protected = {'machine_id', 'implement_id', 'operator_id', 'start_at', 'end_at', 'village_id', 'service',
                     'meter_start', 'meter_end', 'meter_recorded', 'company_id', 'state', 'travel_buffer', 'farmer_id', 'parent_harvest_id'}
        if 'booking_at' in vals:
            raise UserError(_('Original booking timestamp is immutable.'))
        if set(vals) & protected and self.filtered(lambda r: r.state == 'done'):
            raise UserError(_('Completed job details cannot be changed.'))
        completing = self.browse()
        if vals.get('state') == 'done':
            if any(r.state != 'in_progress' for r in self):
                raise UserError(_('Start the job before completing it.'))
            completing = self
        if vals.get('state') == 'in_progress' and any(r.state != 'planned' for r in self):
            raise UserError(_('Schedule the job before starting it.'))
        result = super().write(vals)
        for job in completing:
            if not job.meter_recorded or job.meter_start < 0 or job.meter_end < job.meter_start:
                raise ValidationError(_('Confirm valid start and end engine-meter readings.'))
            if job.meter_end < job.machine_id.engine_hours or job.meter_start < job.machine_id.engine_hours:
                raise ValidationError(_('Meter readings cannot be below the machine current meter. Check previous jobs first.'))
            job.machine_id.write({'engine_hours': job.meter_end})
        if 'state' in vals:
            self.mapped('booking_ids')._sync_dispatch_state()
        return result

    def unlink(self):
        serialize_dispatch(self.env)
        if self.filtered(lambda r: r.state in ('in_progress', 'done')):
            raise UserError(_('Cannot delete in-progress or completed work.'))
        return super().unlink()

    @api.constrains('machine_id', 'implement_id', 'operator_id', 'start_at', 'end_at', 'village_id',
                    'state', 'travel_buffer', 'service', 'company_id', 'priority', 'priority_reason')
    def _check_slot(self):
        for r in self:
            if r.priority and not (r.priority_reason or '').strip():
                raise ValidationError(_('A priority booking needs a documented reason.'))
            if bool(r.start_at) != bool(r.end_at) or (r.start_at and r.end_at <= r.start_at):
                raise ValidationError(_('Provide both slot dates, with end after start.'))
            if r.state not in RESERVED:
                continue
            if not (r.machine_id and r.operator_id and r.start_at and r.end_at):
                raise ValidationError(_('Assign a machine, operator and both slot dates.'))
            if r.service == 'combine':
                if r.machine_id.category != 'combine' or r.implement_id:
                    raise ValidationError(_('Combine jobs require a combine harvester and no separate implement.'))
            elif r.machine_id.category != 'tractor' or r.implement_id.category != r.service:
                raise ValidationError(_('Assign a tractor and the matching implement for this service.'))
            if r.machine_id == r.implement_id:
                raise ValidationError(_('Primary machine and implement must differ.'))
            if r.state != 'done':
                if any(m.availability != 'available' for m in (r.machine_id | r.implement_id)):
                    raise ValidationError(_('A selected machine or implement is unavailable.'))
                if not r.operator_id.active or not r.operator_id.agri_is_operator or r.operator_id.agri_availability != 'available':
                    raise ValidationError(_('The selected operator is unavailable.'))
            machines = (r.machine_id | r.implement_id).ids
            # Check all three resource roles, including machine-vs-implement collisions.
            # Max buffer is 180 minutes, so the broad query remains bounded.
            others = self.sudo().search([
                ('id', '!=', r.id), ('company_id', '=', r.company_id.id), ('state', 'in', RESERVED),
                ('start_at', '<', r.end_at + timedelta(minutes=180)),
                ('end_at', '>', r.start_at - timedelta(minutes=180)),
                '|', '|', ('machine_id', 'in', machines), ('implement_id', 'in', machines),
                ('operator_id', '=', r.operator_id.id)])
            for other in others:
                buffer = timedelta(minutes=max(r.travel_buffer, other.travel_buffer)) if r.village_id != other.village_id else timedelta(0)
                if r.start_at < other.end_at + buffer and other.start_at < r.end_at + buffer:
                    shared = (r.machine_id | r.implement_id) & (other.machine_id | other.implement_id)
                    names = shared.mapped('display_name') + ([r.operator_id.name] if r.operator_id == other.operator_id else [])
                    raise ValidationError(_('Conflict with %(job)s on %(resources)s (including %(minutes)s-minute travel buffer).',
                        job=other.display_name, resources=', '.join(names), minutes=int(buffer.total_seconds()/60)))

    @api.constrains('parent_harvest_id', 'service', 'company_id')
    def _check_parent(self):
        for r in self.filtered('parent_harvest_id'):
            p = r.parent_harvest_id
            if r.service != 'straw_reaper' or p.service != 'combine' or p.state != 'done' or p == r:
                raise ValidationError(_('A straw reaper follow-up must link to a completed combine job.'))

    def action_schedule(self):
        if any(r.state not in ('queued', 'rain', 'blocked') for r in self):
            raise UserError(_('Only waiting bookings can be scheduled.'))
        self.write({'state': 'planned', 'block_reason': False})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_complete(self):
        self.write({'state': 'done'})

    def action_rain_delay(self):
        if any(r.state not in ('planned', 'queued', 'rain', 'blocked') for r in self):
            raise UserError(_('Only waiting work can be rain-delayed.'))
        self.write({'state': 'rain', 'rain_delayed': True, 'farmer_notice_pending': True, 'block_reason': 'Rain delayed'})

    def action_cancel(self):
        if any(r.state in ('done', 'in_progress') for r in self):
            raise UserError(_('Cannot cancel an in-progress or completed job.'))
        self.write({'state': 'cancelled'})

    def action_reschedule(self):
        self.ensure_one()
        if self.state not in ('planned', 'queued', 'rain', 'blocked'):
            raise UserError(_('Only waiting jobs can be rescheduled.'))
        return {'type': 'ir.actions.act_window', 'name': 'Reschedule booking',
            'res_model': 'agri.reschedule.wizard', 'view_mode': 'form', 'target': 'new',
            'context': {'default_schedule_id': self.id,
                        'default_new_start': self.start_at or self.preferred_datetime or fields.Datetime.now(),
                        'default_duration_hours': (self.end_at-self.start_at).total_seconds()/3600 if self.start_at else 1.0}}

    def action_straw_followup(self):
        self.ensure_one()
        serialize_dispatch(self.env)
        if self.service != 'combine' or self.state != 'done':
            raise UserError(_('Complete a combine harvester job first.'))
        followup = self.search([('parent_harvest_id', '=', self.id)], limit=1)
        if not followup:
            followup = self.create({'name': 'Straw Reaper / ' + self.name, 'service': 'straw_reaper',
                'farmer_id': self.farmer_id.id, 'village_id': self.village_id.id,
                'field_name': self.field_name, 'acres': self.acres, 'company_id': self.company_id.id,
                'group_booking': self.group_booking, 'parent_harvest_id': self.id})
            self.message_post(body=_('Straw reaper follow-up created: %s') % followup.display_name)
        return {'type': 'ir.actions.act_window', 'name': 'Straw reaper follow-up', 'res_model': self._name,
                'res_id': followup.id, 'view_mode': 'form', 'target': 'current'}
