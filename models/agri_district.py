from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AgriDistrict(models.Model):
    _name = 'agri.district'
    _description = 'Agricultural District Master'
    _order = 'name'

    name = fields.Char(string='District Name', required=True, index=True)
    code = fields.Char(string='District Code')
    state_id = fields.Many2one('res.country.state', string='State')
    bigha_to_acre = fields.Float(
        string='Bigha to Acre Factor',
        digits=(10, 4),
        required=True,
        default=0.625,
        help='Number of acres equivalent to 1 Bigha in this district.',
    )
    village_ids = fields.One2many('dharti.village', 'district_id', string='Villages')
    village_count = fields.Integer(string='Village Count', compute='_compute_village_count')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Conversion Notes')

    _name_uniq = models.Constraint(
        'unique (name)',
        'A district with this name already exists.',
    )

    @api.constrains('bigha_to_acre')
    def _check_bigha_to_acre(self):
        for district in self:
            if district.bigha_to_acre <= 0:
                raise ValidationError(_('Bigha-to-Acre conversion factor must be greater than zero.'))

    def _compute_village_count(self):
        grouped = self.env['dharti.village']._read_group(
            [('district_id', 'in', self.ids)],
            ['district_id'],
            aggregates=['__count'],
        )
        counts = {district.id: count for district, count in grouped}
        for district in self:
            district.village_count = counts.get(district.id, 0)

    def action_view_villages(self):
        self.ensure_one()
        return {
            'name': _('Villages in %s', self.name),
            'type': 'ir.actions.act_window',
            'res_model': 'dharti.village',
            'view_mode': 'list,form',
            'domain': [('district_id', '=', self.id)],
            'context': {'default_district_id': self.id},
        }
