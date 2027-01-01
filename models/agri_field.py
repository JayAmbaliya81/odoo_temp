from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


CROP_SELECTION = [
    ('soybean', 'Soybean'),
    ('wheat', 'Wheat'),
    ('gram', 'Gram (Chana)'),
    ('maize', 'Maize'),
    ('cotton', 'Cotton'),
    ('other', 'Other'),
]


class AgriField(models.Model):
    _name = 'dharti.field'
    _description = 'Saved Field Profile'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'farmer_id, name'

    name = fields.Char(string='Field Name', required=True, tracking=True)
    farmer_id = fields.Many2one(
        'res.partner',
        string='Farmer',
        required=True,
        ondelete='cascade',
        domain="[('is_farmer', '=', True)]",
        tracking=True,
        index=True,
    )
    village_id = fields.Many2one(
        'dharti.village',
        string='Village / Location',
        required=True,
        ondelete='restrict',
        tracking=True,
    )
    district_id = fields.Many2one(
        'agri.district',
        string='District',
        related='village_id.district_id',
        store=True,
        readonly=True,
    )
    bigha_to_acre = fields.Float(
        string='Conversion Factor (Acres/Bigha)',
        related='district_id.bigha_to_acre',
        digits=(10, 4),
        readonly=True,
    )
    area_bigha = fields.Float(
        string='Area (Bigha)',
        required=True,
        digits=(10, 2),
        tracking=True,
    )
    area_acres = fields.Float(
        string='Area (Acres)',
        compute='_compute_area_acres',
        store=True,
        readonly=False,
        digits=(10, 2),
        tracking=True,
        help='Automatically calculated from Area (Bigha) using the district conversion factor.',
    )
    usual_crop = fields.Selection(
        CROP_SELECTION,
        string='Usual Crop',
        required=True,
        default='soybean',
        tracking=True,
    )
    soil_type = fields.Selection(
        [
            ('black', 'Black Soil (Kali Mitti)'),
            ('loamy', 'Loamy'),
            ('sandy', 'Sandy'),
            ('mixed', 'Mixed'),
        ],
        string='Soil Type',
        default='black',
    )
    landmark = fields.Char(string='Landmark / Location Notes')
    active = fields.Boolean(default=True)

    @api.depends('name', 'village_id.name', 'area_acres')
    def _compute_display_name(self):
        for field in self:
            parts = [field.name or '']
            if field.village_id:
                parts.append(field.village_id.name)
            label = ' - '.join(parts)
            if field.area_acres:
                label = f'{label} ({field.area_acres:.2f} acres)'
            field.display_name = label

    @api.depends('area_bigha', 'bigha_to_acre')
    def _compute_area_acres(self):
        for field in self:
            factor = field.bigha_to_acre or 0.625
            field.area_acres = round((field.area_bigha or 0.0) * factor, 2)

    @api.onchange('farmer_id')
    def _onchange_farmer_id(self):
        if self.farmer_id and self.farmer_id.village_id and not self.village_id:
            self.village_id = self.farmer_id.village_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('village_id') and vals.get('farmer_id'):
                farmer = self.env['res.partner'].browse(vals['farmer_id'])
                if farmer.village_id:
                    vals['village_id'] = farmer.village_id.id
        return super().create(vals_list)

    @api.constrains('area_bigha', 'area_acres')
    def _check_area(self):
        for field in self:
            if field.area_bigha <= 0:
                raise ValidationError(_('Area in Bigha must be greater than zero.'))
            if field.area_acres < 0:
                raise ValidationError(_('Area in Acres cannot be negative.'))
