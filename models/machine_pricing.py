from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AgriMachinePricing(models.Model):
    _name = 'agri.machine.pricing'
    _description = 'Agriculture Machine Pricing'
    _rec_name = 'name'
    _order = 'machine_type'

    name = fields.Char(
        string='Machine / Service Name',
        required=True
    )

    machine_type = fields.Selection(
        [
            ('tractor_rotavator', 'Tractor + Rotavator'),
            ('seed_drill', 'Seed Drill'),
            ('combine_harvester', 'Combine Harvester'),
            ('small_tools', 'Small Tools'),
        ],
        string='Machine Type',
        required=True
    )

    billing_unit = fields.Selection(
        [
            ('hour', 'Per Hour'),
            ('acre', 'Per Acre'),
            ('day', 'Per Day'),
        ],
        string='Billing Unit',
        required=True
    )

    rate = fields.Monetary(
        string='Rental Rate',
        required=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id
    )

    product_id = fields.Many2one(
        'product.product',
        string='Invoice Service Product',
        domain="[('sale_ok', '=', True)]",
        help='Select the service product used on customer invoices.'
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
                    _('Rental rate must be greater than zero.')
                )

    _unique_machine_type = models.Constraint(
        'UNIQUE(machine_type)',
        'Pricing for this machine type already exists.',
    )
