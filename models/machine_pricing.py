from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AgriMachinePricing(models.Model):
    _name = 'agri.machine.pricing'
    _description = 'Agriculture Machine Pricing'
    _order = 'name'

    name = fields.Char(
        string='Machine / Service Name',
        required=True
    )

    machine_type = fields.Selection(
        [
            ('tractor_rotavator', 'Tractor + Rotavator'),
            ('seed_drill', 'Seed Drill'),
            ('combine_harvester', 'Combine Harvester'),
        ],
        string='Machine Type',
        required=True
    )

    billing_unit = fields.Selection(
        [
            ('hour', 'Per Hour'),
            ('acre', 'Per Acre'),
        ],
        string='Billing Unit',
        required=True
    )

    rate = fields.Monetary(
        string='Rate',
        required=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        required=True,
        default=lambda self: self.env.company.currency_id
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    @api.constrains('rate')
    def _check_rate(self):
        for rec in self:
            if rec.rate <= 0:
                raise ValidationError(
                    _('Rate must be greater than zero.')
                )

    _sql_constraints = [
        (
            'unique_machine_pricing',
            'UNIQUE(machine_type)',
            'Pricing already exists for this machine type.'
        )
    ]
