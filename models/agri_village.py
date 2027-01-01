from odoo import _, api, fields, models


class AgriVillage(models.Model):
    _name = 'dharti.village'
    _description = 'Village Master'
    _order = 'district_id, name'
    _rec_names_search = ('name', 'tehsil', 'pin_code')

    name = fields.Char(string='Village Name', required=True, index=True)
    district_id = fields.Many2one(
        'agri.district',
        string='District',
        required=True,
        ondelete='restrict',
        index=True,
    )
    tehsil = fields.Char(string='Tehsil / Block')
    pin_code = fields.Char(string='PIN Code')
    distance_from_hub_km = fields.Float(string='Distance from Hub (km)', digits=(6, 1))
    bigha_to_acre = fields.Float(
        string='Bigha to Acre Factor',
        related='district_id.bigha_to_acre',
        digits=(10, 4),
        readonly=True,
    )
    farmer_count = fields.Integer(string='Farmers', compute='_compute_farmer_count')
    active = fields.Boolean(default=True)

    _village_district_uniq = models.Constraint(
        'unique (name, district_id)',
        'A village with this name already exists in the selected district.',
    )

    @api.depends('name', 'district_id.name')
    def _compute_display_name(self):
        for village in self:
            if village.district_id:
                village.display_name = f'{village.name} ({village.district_id.name})'
            else:
                village.display_name = village.name or ''

    def _compute_farmer_count(self):
        grouped = self.env['res.partner']._read_group(
            [('village_id', 'in', self.ids), ('is_farmer', '=', True)],
            ['village_id'],
            aggregates=['__count'],
        )
        counts = {village.id: count for village, count in grouped}
        for village in self:
            village.farmer_count = counts.get(village.id, 0)

    def action_view_farmers(self):
        self.ensure_one()
        return {
            'name': _('Farmers in %s', self.name),
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'view_mode': 'list,kanban,form',
            'domain': [('village_id', '=', self.id), ('is_farmer', '=', True)],
            'context': {
                'default_is_farmer': True,
                'default_village_id': self.id,
            },
        }
