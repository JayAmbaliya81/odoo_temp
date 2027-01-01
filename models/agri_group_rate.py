from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


SERVICE_RATES = {
    'tractor_rotavator': (1000.0, 'hour'),
    'seed_drill': (900.0, 'acre'),
    'combine_harvester': (2000.0, 'acre'),
    'small_tools': (300.0, 'day'),
}

SERVICE_SELECTION = [
    ('tractor_rotavator', 'Tractor + Rotavator'),
    ('seed_drill', 'Seed Drill'),
    ('combine_harvester', 'Combine Harvester'),
    ('small_tools', 'Small Tools'),
]

RATE_UNIT_SELECTION = [
    ('hour', 'Per Hour'),
    ('acre', 'Per Acre'),
    ('day', 'Per Day'),
]


class AgriGroupRate(models.Model):
    _name = 'dharti.group.rate'
    _description = 'Agreed Group Rental Rate'
    _order = 'name'

    name = fields.Char(string='Rate Plan Name', required=True)
    service_type = fields.Selection(
        SERVICE_SELECTION,
        string='Service Type',
        required=True,
        default='seed_drill',
    )
    standard_rate = fields.Float(
        string='Standard Rate (₹)',
        compute='_compute_standard_rate',
        digits=(10, 2),
    )
    rate_unit = fields.Selection(
        RATE_UNIT_SELECTION,
        string='Rate Unit',
        compute='_compute_rate_unit',
        store=True,
    )
    agreed_rate = fields.Float(
        string='Agreed Group Rate (₹)',
        required=True,
        digits=(10, 2),
    )
    min_families = fields.Integer(string='Minimum Families', default=5)
    village_id = fields.Many2one('dharti.village', string='Applicable Village')
    organizer_id = fields.Many2one(
        'res.partner',
        string='Sarpanch / Organizer',
        domain="[('is_farmer', '=', True)]",
    )
    valid_from = fields.Date(string='Valid From')
    valid_to = fields.Date(string='Valid Until')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Agreement Notes')

    @api.depends('service_type')
    def _compute_standard_rate(self):
        for plan in self:
            rate, _unit = SERVICE_RATES.get(plan.service_type, (0.0, 'hour'))
            plan.standard_rate = rate

    @api.depends('service_type')
    def _compute_rate_unit(self):
        for plan in self:
            _rate, unit = SERVICE_RATES.get(plan.service_type, (0.0, 'hour'))
            plan.rate_unit = unit

    @api.constrains('agreed_rate', 'min_families')
    def _check_positive_values(self):
        for plan in self:
            if plan.agreed_rate < 0:
                raise ValidationError(_('Agreed group rate cannot be negative.'))
            if plan.min_families < 1:
                raise ValidationError(_('Minimum families must be at least 1.'))

    @api.constrains('valid_from', 'valid_to')
    def _check_dates(self):
        for plan in self:
            if plan.valid_from and plan.valid_to and plan.valid_from > plan.valid_to:
                raise ValidationError(_('Valid From date cannot be after Valid Until date.'))
