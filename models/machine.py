from odoo import api, fields, models, Command, _
from odoo.exceptions import ValidationError, UserError

CATEGORIES = [('tractor', 'Tractor'), ('seed_drill', 'Seed Drill'),
              ('combine', 'Combine Harvester'), ('straw_reaper', 'Straw Reaper'),
              ('rotavator', 'Rotavator')]
WAITING = ['queued', 'planned', 'rain', 'blocked']


def serialize_dispatch(env):
    """Update one persistent row, not just an advisory lock. PostgreSQL can
    reject a stale concurrent transaction; Odoo can retry it on a fresh snapshot.
    All dispatcher mutations use this guard (small single-business deployment).
    """
    guard = env.ref('odoo_temp.dispatch_guard', raise_if_not_found=False)
    if guard:
        env.cr.execute('UPDATE agri_dispatch_guard SET revision = revision + 1 WHERE id = %s', (guard.id,))


class DispatchGuard(models.Model):
    _name = 'agri.dispatch.guard'
    _description = 'Dispatch concurrency guard'
    revision = fields.Integer(default=0)


class Equipment(models.Model):
    _name = 'agri.equipment'
    _description = 'Agricultural Machine or Implement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'category, name'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, copy=False, index=True)
    category = fields.Selection(CATEGORIES, required=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company)
    availability = fields.Selection([('available', 'Available'), ('service', 'In Service'),
                                      ('broken', 'Breakdown')], default='available', required=True, tracking=True)
    engine_hours = fields.Float(default=0, tracking=True, digits=(12, 2))
    last_service_hours = fields.Float(default=0, tracking=True, digits=(12, 2))
    service_interval = fields.Float(default=250, help='0 disables engine-hour servicing for non-powered implements.')
    next_service_hours = fields.Float(compute='_compute_service', store=True)
    service_due = fields.Boolean(compute='_compute_service', store=True)
    maintenance_equipment_id = fields.Many2one('maintenance.equipment', copy=False, readonly=True, check_company=True, ondelete='restrict')
    mechanic_id = fields.Many2one('res.users', string='Mechanic / Technician', check_company=True, tracking=True)
    maintenance_team_id = fields.Many2one('maintenance.team', check_company=True)
    part_rule_ids = fields.One2many('agri.part.rule', 'equipment_id', string='Required spare parts')
    request_ids = fields.One2many('maintenance.request', 'agri_equipment_id', string='Maintenance requests')
    low_parts = fields.Boolean(compute='_compute_low_parts')
    _unique_code = models.Constraint('UNIQUE(company_id, code)', 'Machine code must be unique per company.')
    _meter_values = models.Constraint('CHECK(engine_hours >= 0 AND last_service_hours >= 0 AND service_interval >= 0 AND engine_hours >= last_service_hours)', 'Invalid engine-hour or service values.')

    @api.depends('engine_hours', 'last_service_hours', 'service_interval')
    def _compute_service(self):
        for rec in self:
            rec.next_service_hours = rec.last_service_hours + rec.service_interval if rec.service_interval else 0
            rec.service_due = bool(rec.service_interval and rec.engine_hours >= rec.next_service_hours)

    def _compute_low_parts(self):
        for rec in self:
            rec.low_parts = any(rec.part_rule_ids.mapped('low_stock'))

    @api.model_create_multi
    def create(self, vals_list):
        serialize_dispatch(self.env)
        for vals in vals_list:
            if vals.get('category') in ('seed_drill', 'straw_reaper', 'rotavator'):
                vals.setdefault('service_interval', 0)
        records = super().create(vals_list)
        for rec in records:
            rec._ensure_native_equipment()
        records._check_service_due()
        return records

    def _ensure_native_equipment(self):
        for rec in self:
            if not rec.maintenance_equipment_id:
                native = self.env['maintenance.equipment'].sudo().with_company(rec.company_id).create({
                    'name': '%s [%s]' % (rec.name, rec.code), 'company_id': rec.company_id.id,
                    'technician_user_id': rec.mechanic_id.id,
                    'maintenance_team_id': rec.maintenance_team_id.id,
                })
                # Bypass our write hook for this internal link only.
                super(Equipment, rec).write({'maintenance_equipment_id': native.id})

    def write(self, vals):
        serialize_dispatch(self.env)
        if 'engine_hours' in vals and any(vals['engine_hours'] < r.engine_hours for r in self):
            raise ValidationError(_('Engine meter cannot move backwards.'))
        if 'category' in vals or 'company_id' in vals:
            for r in self:
                if (('category' in vals and vals['category'] != r.category) or
                        ('company_id' in vals and vals['company_id'] != r.company_id.id)):
                    raise UserError(_('Machine category and company cannot be changed after registration.'))
        result = super().write(vals)
        if set(vals) & {'name', 'code', 'mechanic_id', 'maintenance_team_id'}:
            for r in self:
                r.maintenance_equipment_id.sudo().write({'name': '%s [%s]' % (r.name, r.code),
                    'technician_user_id': r.mechanic_id.id, 'maintenance_team_id': r.maintenance_team_id.id})
        if vals.get('availability') in ('service', 'broken'):
            for r in self:
                r._block_jobs(_('Machine unavailable: %s') % r.display_name)
        if set(vals) & {'engine_hours', 'last_service_hours', 'service_interval', 'mechanic_id', 'maintenance_team_id'}:
            self._check_service_due()
        return result

    def _block_jobs(self, reason):
        self.ensure_one()
        jobs = self.env['agri.schedule'].sudo().search([
            ('state', 'in', WAITING + ['in_progress']), '|',
            ('machine_id', '=', self.id), ('implement_id', '=', self.id)])
        for job in jobs:
            # Keep the assignments for traceability; blocked jobs hold no slots.
            job.write({'state': 'blocked', 'block_reason': reason, 'farmer_notice_pending': True})
            job.message_post(body=reason)
        return jobs

    def _new_request(self, kind):
        self.ensure_one()
        self._ensure_native_equipment()
        Request = self.env['maintenance.request'].sudo().with_company(self.company_id)
        team = self.maintenance_team_id or Request.env['maintenance.team'].search([
            ('company_id', 'in', [False, self.company_id.id])], limit=1)
        if not team:
            raise UserError(_('Create a Maintenance Team first.'))
        users = self.mechanic_id or team.member_ids[:1]
        vals = {'name': ('Service Due: ' if kind == 'service' else 'Breakdown: ') + self.display_name,
                'company_id': self.company_id.id, 'equipment_id': self.maintenance_equipment_id.id,
                'agri_equipment_id': self.id, 'agri_kind': kind, 'maintenance_team_id': team.id,
                'maintenance_type': 'preventive' if kind == 'service' else 'corrective',
                'priority': '3' if kind == 'breakdown' else '2',
                'user_ids': [Command.set(users.ids)],
                'agri_part_ids': [Command.create({'product_id': p.product_id.id,
                    'minimum_qty': p.minimum_qty}) for p in self.part_rule_ids]}
        req = Request.create(vals)
        for user in users:
            req.activity_schedule('mail.mail_activity_data_todo', user_id=user.id,
                                  summary=req.name, note='Check machine and spare-parts checklist.')
        if req.agri_low_parts:
            req.message_post(body=_('Warning: one or more spare parts are below minimum stock.'))
        return req

    def _check_service_due(self):
        for rec in self.filtered('service_due'):
            existing = self.env['maintenance.request'].sudo().search_count([
                ('agri_equipment_id', '=', rec.id), ('agri_kind', '=', 'service'),
                ('state', 'not in', ['done', 'cancelled'])])
            if not existing:
                rec._new_request('service')

    @api.model
    def _cron_service_due(self):
        serialize_dispatch(self.env)
        self.sudo().search([('service_due', '=', True)])._check_service_due()

    def action_report_breakdown(self):
        self.ensure_one()
        serialize_dispatch(self.env)
        if not self.mechanic_id:
            raise UserError(_('Assign a mechanic before reporting a breakdown.'))
        self.write({'availability': 'broken'})
        req = self.env['maintenance.request'].sudo().search([
            ('agri_equipment_id', '=', self.id), ('agri_kind', '=', 'breakdown'),
            ('state', 'not in', ['done', 'cancelled'])], limit=1) or self._new_request('breakdown')
        return {'type': 'ir.actions.act_window', 'name': 'Breakdown request',
                'res_model': 'maintenance.request', 'res_id': req.id,
                'view_mode': 'form', 'views': [(self.env.ref('odoo_temp.view_agri_maintenance_form').id, 'form')]}

    def action_begin_service(self):
        for rec in self:
            serialize_dispatch(self.env)
            if rec.availability != 'available':
                raise UserError(_('Machine must be available before starting planned service.'))
            if self.env['agri.schedule'].sudo().search_count([
                    ('state', '=', 'in_progress'), '|', ('machine_id', '=', rec.id), ('implement_id', '=', rec.id)]):
                raise UserError(_('Finish the active job before starting planned service.'))
            existing = self.env['maintenance.request'].sudo().search_count([
                ('agri_equipment_id', '=', rec.id), ('agri_kind', '=', 'service'), ('state', 'not in', ['done', 'cancelled'])])
            if not existing:
                rec._new_request('service')
            rec.write({'availability': 'service'})

    def action_release(self):
        for rec in self:
            serialize_dispatch(self.env)
            if self.env['maintenance.request'].sudo().search_count([
                ('agri_equipment_id', '=', rec.id), ('agri_kind', '=', 'breakdown' if rec.availability == 'broken' else 'service'),
                ('state', 'not in', ['done', 'cancelled'])]):
                raise UserError(_('Complete or cancel the relevant open maintenance request first.'))
            rec.write({'availability': 'available'})


class PartRule(models.Model):
    _name = 'agri.part.rule'
    _description = 'Equipment spare-parts minimum'
    equipment_id = fields.Many2one('agri.equipment', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='equipment_id.company_id', store=True)
    product_id = fields.Many2one('product.product', required=True)
    minimum_qty = fields.Float(required=True, default=1)
    on_hand = fields.Float(compute='_compute_stock')
    low_stock = fields.Boolean(compute='_compute_stock')
    _positive_minimum = models.Constraint('CHECK(minimum_qty > 0)', 'Minimum quantity must be positive.')

    def _compute_stock(self):
        for line in self:
            qty = line.product_id.with_company(line.company_id or self.env.company).with_context(allowed_company_ids=[(line.company_id or self.env.company).id]).qty_available
            line.on_hand = qty
            line.low_stock = qty < line.minimum_qty


class MaintenancePart(models.Model):
    _name = 'agri.maintenance.part'
    _description = 'Maintenance spare-parts checklist'
    request_id = fields.Many2one('maintenance.request', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='request_id.company_id', store=True)
    product_id = fields.Many2one('product.product', required=True)
    minimum_qty = fields.Float(default=1, required=True)
    on_hand = fields.Float(compute='_compute_stock')
    low_stock = fields.Boolean(compute='_compute_stock')
    checked = fields.Boolean(string='Physically checked')
    _positive_minimum = models.Constraint('CHECK(minimum_qty > 0)', 'Minimum quantity must be positive.')

    def _compute_stock(self):
        for line in self:
            company = line.company_id or self.env.company
            line.on_hand = line.product_id.with_company(company).with_context(allowed_company_ids=[company.id]).qty_available
            line.low_stock = line.on_hand < line.minimum_qty


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'
    agri_equipment_id = fields.Many2one('agri.equipment', ondelete='restrict', check_company=True, copy=False)
    agri_kind = fields.Selection([('service', 'Engine-hour service'), ('breakdown', 'Breakdown')], copy=False)
    agri_part_ids = fields.One2many('agri.maintenance.part', 'request_id', copy=False)
    agri_low_parts = fields.Boolean(compute='_compute_agri_low_parts')

    def _compute_agri_low_parts(self):
        for rec in self:
            rec.agri_low_parts = any(rec.agri_part_ids.mapped('low_stock'))

    def write(self, vals):
        completed = self.filtered(lambda r: r.agri_equipment_id and r.agri_kind == 'service' and r.state != 'done') if vals.get('state') == 'done' else self.browse()
        if completed:
            serialize_dispatch(self.env)
        result = super().write(vals)
        for req in completed:
            req.agri_equipment_id.sudo().write({'last_service_hours': req.agri_equipment_id.engine_hours})
        return result

    def action_agri_done(self):
        self.write({'state': 'done'})


class Employee(models.Model):
    _inherit = 'hr.employee'
    agri_is_operator = fields.Boolean(string='Agri operator', default=False, groups='hr.group_hr_user')
    agri_availability = fields.Selection([('available', 'Available'), ('leave', 'On Leave'),
        ('own_field', 'Sowing Own Field')], default='available', required=True, string='Dispatch availability', groups='hr.group_hr_user')

    def write(self, vals):
        relevant = set(vals) & {'agri_is_operator', 'agri_availability', 'active', 'company_id'}
        if relevant:
            serialize_dispatch(self.env)
        result = super().write(vals)
        if relevant:
            for emp in self:
                jobs = self.env['agri.schedule'].sudo().search([('operator_id', '=', emp.id), ('state', 'in', ['planned', 'in_progress'])])
                affected = jobs.filtered(lambda j: not emp.agri_is_operator or not emp.active or emp.agri_availability != 'available' or emp.company_id != j.company_id)
                if affected:
                    affected.write({'state': 'blocked', 'block_reason': 'Operator unavailable: ' + emp.name, 'farmer_notice_pending': True})
        return result
