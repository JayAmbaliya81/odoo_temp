from odoo import _, api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_farmer = fields.Boolean(
        string='Is a Farmer',
        default=False,
        tracking=True,
        help='Check if this contact is a farmer customer of Dharti Agri Rentals.',
    )
    village_id = fields.Many2one(
        'dharti.village',
        string='Village',
        tracking=True,
        index=True,
    )
    district_id = fields.Many2one(
        'agri.district',
        string='District',
        related='village_id.district_id',
        store=True,
        readonly=True,
    )
    is_sarpanch = fields.Boolean(
        string='Sarpanch / Group Coordinator',
        default=False,
        tracking=True,
        help='Indicates a village head or group coordinator who books machinery for multiple families.',
    )
    farmer_notes = fields.Text(string='Farmer Notes')
    agri_field_ids = fields.One2many(
        'dharti.field',
        'farmer_id',
        string='Saved Fields',
    )
    agri_field_count = fields.Integer(
        string='Saved Fields Count',
        compute='_compute_agri_counts',
    )
    agri_booking_ids = fields.One2many(
        'dharti.booking',
        'farmer_id',
        string='Equipment Bookings',
    )
    agri_booking_count = fields.Integer(
        string='Bookings Count',
        compute='_compute_agri_counts',
    )
    total_land_bigha = fields.Float(
        string='Total Land (Bigha)',
        compute='_compute_total_land',
        digits=(10, 2),
    )
    total_land_acres = fields.Float(
        string='Total Land (Acres)',
        compute='_compute_total_land',
        digits=(10, 2),
    )

    def _compute_agri_counts(self):
        field_grouped = self.env['dharti.field']._read_group(
            [('farmer_id', 'in', self.ids)],
            ['farmer_id'],
            aggregates=['__count'],
        )
        field_counts = {partner.id: count for partner, count in field_grouped}

        booking_grouped = self.env['dharti.booking']._read_group(
            [('farmer_id', 'in', self.ids)],
            ['farmer_id'],
            aggregates=['__count'],
        )
        booking_counts = {partner.id: count for partner, count in booking_grouped}

        for partner in self:
            partner.agri_field_count = field_counts.get(partner.id, 0)
            partner.agri_booking_count = booking_counts.get(partner.id, 0)

    @api.depends('agri_field_ids.area_bigha', 'agri_field_ids.area_acres')
    def _compute_total_land(self):
        for partner in self:
            partner.total_land_bigha = sum(partner.agri_field_ids.mapped('area_bigha'))
            partner.total_land_acres = sum(partner.agri_field_ids.mapped('area_acres'))

    @api.onchange('village_id')
    def _onchange_village_id(self):
        if self.village_id and not self.city:
            self.city = self.village_id.district_id.name

    def action_view_agri_fields(self):
        self.ensure_one()
        return {
            'name': _('Saved Fields - %s', self.name),
            'type': 'ir.actions.act_window',
            'res_model': 'dharti.field',
            'view_mode': 'list,form',
            'domain': [('farmer_id', '=', self.id)],
            'context': {
                'default_farmer_id': self.id,
                'default_village_id': self.village_id.id,
            },
        }

    def action_view_agri_bookings(self):
        self.ensure_one()
        return {
            'name': _('Bookings - %s', self.name),
            'type': 'ir.actions.act_window',
            'res_model': 'dharti.booking',
            'view_mode': 'list,kanban,form',
            'domain': [('farmer_id', '=', self.id)],
            'context': {
                'default_farmer_id': self.id,
                'default_village_id': self.village_id.id,
            },
        }
