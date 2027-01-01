from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .agri_field import CROP_SELECTION
from .agri_group_rate import RATE_UNIT_SELECTION, SERVICE_RATES, SERVICE_SELECTION


BOOKING_STATES = [
    ('inquiry', 'Inquiry'),
    ('confirmed', 'Confirmed'),
    ('scheduled', 'Scheduled'),
    ('in_progress', 'In Progress'),
    ('done', 'Done'),
    ('cancelled', 'Cancelled'),
]

REQUEST_SOURCE_SELECTION = [
    ('phone_call', 'Phone Call'),
    ('missed_call', 'Missed Call'),
    ('whatsapp_voice', 'WhatsApp Voice Note'),
    ('walk_in', 'Walk-In'),
]

HINDI_MACHINE_LABELS = {
    'tractor_rotavator': 'ट्रैक्टर + रोटावेटर',
    'seed_drill': 'सीड ड्रिल',
    'combine_harvester': 'कंबाइन हार्वेस्टर',
    'small_tools': 'छोटे कृषि उपकरण',
}

HINDI_RATE_UNIT_LABELS = {
    'hour': 'प्रति घंटा',
    'acre': 'प्रति एकड़',
    'day': 'प्रति दिन',
}

HINDI_STATUS_LABELS = {
    'inquiry': 'पूछताछ प्राप्त',
    'confirmed': 'पुष्ट (कन्फर्म)',
    'scheduled': 'निर्धारित (शेड्यूल)',
    'in_progress': 'कार्य प्रगति पर',
    'done': 'पूर्ण',
    'cancelled': 'रद्द',
}


class AgriBooking(models.Model):
    _name = 'dharti.booking'
    _description = 'Agricultural Equipment Booking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'preferred_datetime asc, id desc'

    name = fields.Char(
        string='Booking ID',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        index=True,
    )
    state = fields.Selection(
        BOOKING_STATES,
        string='Status',
        required=True,
        default='inquiry',
        tracking=True,
        group_expand='_expand_states',
        index=True,
    )
    farmer_id = fields.Many2one(
        'res.partner',
        string='Farmer',
        required=True,
        domain="[('is_farmer', '=', True)]",
        tracking=True,
        index=True,
    )
    farmer_phone = fields.Char(
        string='Phone',
        related='farmer_id.phone',
        readonly=True,
    )
    field_id = fields.Many2one(
        'dharti.field',
        string='Saved Field',
        domain="[('farmer_id', '=', farmer_id)]",
        tracking=True,
        help='Pick a saved field profile to auto-fill village, area, and crop.',
    )
    village_id = fields.Many2one(
        'dharti.village',
        string='Village',
        required=True,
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
    bigha_to_acre = fields.Float(
        string='Bigha to Acre Factor',
        related='district_id.bigha_to_acre',
        digits=(10, 4),
        readonly=True,
    )
    area_bigha = fields.Float(
        string='Area (Bigha)',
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
    )
    request_source = fields.Selection(
        REQUEST_SOURCE_SELECTION,
        string='Request Source',
        required=True,
        default='phone_call',
        tracking=True,
    )
    service_type = fields.Selection(
        SERVICE_SELECTION,
        string='Service Requested',
        required=True,
        default='tractor_rotavator',
        tracking=True,
    )
    crop = fields.Selection(
        CROP_SELECTION,
        string='Crop',
        required=True,
        default='soybean',
        tracking=True,
    )
    booking_timestamp = fields.Datetime(
        string='Request Received At',
        default=fields.Datetime.now,
        required=True,
        readonly=True,
        copy=False,
    )
    preferred_datetime = fields.Datetime(
        string='Preferred Date & Time',
        required=True,
        default=fields.Datetime.now,
        tracking=True,
    )

    # Group Booking Fields
    is_group_booking = fields.Boolean(
        string='Group Booking',
        default=False,
        tracking=True,
        help='Enable when booking on behalf of multiple families (e.g., via Sarpanch).',
    )
    group_name = fields.Char(string='Group / Cluster Name')
    group_organizer_id = fields.Many2one(
        'res.partner',
        string='Sarpanch / Group Organizer',
        domain="[('is_farmer', '=', True)]",
        tracking=True,
    )
    family_count = fields.Integer(
        string='Number of Families',
        default=1,
        tracking=True,
    )
    group_member_ids = fields.Many2many(
        'res.partner',
        'agri_booking_group_member_rel',
        'booking_id',
        'partner_id',
        string='Participating Farmers',
        domain="[('is_farmer', '=', True)]",
    )
    apply_group_rate = fields.Boolean(
        string='Apply Agreed Group Rate',
        default=False,
        tracking=True,
    )
    group_rate_id = fields.Many2one(
        'dharti.group.rate',
        string='Agreed Group Rate Plan',
        domain="[('service_type', '=', service_type)]",
        tracking=True,
    )
    standard_rate = fields.Float(
        string='Standard Rate (₹)',
        compute='_compute_pricing',
        digits=(10, 2),
    )
    rate_unit = fields.Selection(
        RATE_UNIT_SELECTION,
        string='Rate Unit',
        compute='_compute_pricing',
    )
    agreed_rate = fields.Float(
        string='Applied Rate (₹)',
        compute='_compute_agreed_rate',
        store=True,
        readonly=False,
        digits=(10, 2),
        tracking=True,
    )

    # Notes & Hindi Confirmation
    notes = fields.Text(string='Request / Voice Note Summary')
    last_hindi_message = fields.Text(
        string='Last Hindi Confirmation',
        readonly=True,
        copy=False,
    )
    confirmation_sent = fields.Boolean(
        string='Confirmation Sent',
        default=False,
        copy=False,
        tracking=True,
    )
    confirmation_sent_at = fields.Datetime(
        string='Confirmation Sent At',
        readonly=True,
        copy=False,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )

    @api.model
    def _expand_states(self, states, domain):
        return [key for key, _label in BOOKING_STATES]

    @api.depends('area_bigha', 'bigha_to_acre')
    def _compute_area_acres(self):
        for booking in self:
            if booking.area_bigha:
                factor = booking.bigha_to_acre or 0.625
                booking.area_acres = round(booking.area_bigha * factor, 2)
            elif not booking.field_id:
                booking.area_acres = 0.0

    @api.depends('service_type')
    def _compute_pricing(self):
        for booking in self:
            rate, unit = SERVICE_RATES.get(booking.service_type, (0.0, 'hour'))
            booking.standard_rate = rate
            booking.rate_unit = unit

    @api.depends(
        'service_type',
        'standard_rate',
        'apply_group_rate',
        'group_rate_id',
        'group_rate_id.agreed_rate',
        'group_rate_id.service_type',
    )
    def _compute_agreed_rate(self):
        for booking in self:
            if (
                booking.apply_group_rate
                and booking.group_rate_id
                and booking.group_rate_id.service_type == booking.service_type
            ):
                booking.agreed_rate = booking.group_rate_id.agreed_rate
            else:
                booking.agreed_rate = booking.standard_rate

    @api.onchange('farmer_id')
    def _onchange_farmer_id(self):
        if not self.farmer_id:
            self.field_id = False
            return

        if self.farmer_id.village_id:
            self.village_id = self.farmer_id.village_id

        if self.field_id and self.field_id.farmer_id != self.farmer_id:
            self.field_id = False

        if not self.field_id and len(self.farmer_id.agri_field_ids) == 1:
            self.field_id = self.farmer_id.agri_field_ids[0]
            self._apply_field_profile()

        if self.farmer_id.is_sarpanch and not self.group_organizer_id:
            self.group_organizer_id = self.farmer_id

    @api.onchange('field_id')
    def _onchange_field_id(self):
        self._apply_field_profile()

    def _apply_field_profile(self):
        if self.field_id:
            self.village_id = self.field_id.village_id
            self.area_bigha = self.field_id.area_bigha
            self.area_acres = self.field_id.area_acres
            self.crop = self.field_id.usual_crop

    @api.onchange('is_group_booking')
    def _onchange_is_group_booking(self):
        if self.is_group_booking:
            if self.family_count < 2:
                self.family_count = 2
            if self.farmer_id and self.farmer_id.is_sarpanch and not self.group_organizer_id:
                self.group_organizer_id = self.farmer_id
        else:
            self.family_count = 1
            self.apply_group_rate = False
            self.group_rate_id = False

    @api.onchange('service_type')
    def _onchange_service_type(self):
        if self.group_rate_id and self.group_rate_id.service_type != self.service_type:
            self.group_rate_id = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('dharti.booking') or _('New')

            if vals.get('field_id'):
                field = self.env['dharti.field'].browse(vals['field_id'])
                vals.setdefault('village_id', field.village_id.id)
                vals.setdefault('area_bigha', field.area_bigha)
                vals.setdefault('area_acres', field.area_acres)
                vals.setdefault('crop', field.usual_crop)
            elif not vals.get('village_id') and vals.get('farmer_id'):
                farmer = self.env['res.partner'].browse(vals['farmer_id'])
                if farmer.village_id:
                    vals['village_id'] = farmer.village_id.id

        return super().create(vals_list)

    @api.constrains('family_count', 'area_bigha', 'area_acres', 'agreed_rate')
    def _check_booking_values(self):
        for booking in self:
            if booking.family_count < 1:
                raise ValidationError(_('Number of families must be at least 1.'))
            if booking.area_bigha < 0 or booking.area_acres < 0:
                raise ValidationError(_('Field area cannot be negative.'))
            if booking.agreed_rate < 0:
                raise ValidationError(_('Applied rate cannot be negative.'))

    # Workflow Actions
    def action_confirm(self):
        for booking in self:
            if booking.state == 'cancelled':
                raise UserError(_('Cancelled bookings must be reset to Inquiry before confirming.'))
            booking.state = 'confirmed'

    def action_schedule(self):
        for booking in self:
            if booking.state == 'cancelled':
                raise UserError(_('Cannot schedule a cancelled booking.'))
            booking.state = 'scheduled'

    def action_start(self):
        for booking in self:
            if booking.state == 'cancelled':
                raise UserError(_('Cannot start a cancelled booking.'))
            booking.state = 'in_progress'

    def action_done(self):
        for booking in self:
            if booking.state == 'cancelled':
                raise UserError(_('Cannot mark a cancelled booking as Done.'))
            booking.state = 'done'

    def action_cancel(self):
        for booking in self:
            if booking.state == 'done':
                raise UserError(_('Completed bookings cannot be cancelled.'))
            booking.state = 'cancelled'

    def action_reset_inquiry(self):
        self.write({'state': 'inquiry'})

    # Hindi Confirmation Notifications
    def _format_hindi_confirmation_message(self):
        self.ensure_one()
        tz = self.env.user.tz or 'Asia/Kolkata'
        localized_dt = fields.Datetime.context_timestamp(
            self.with_context(tz=tz),
            self.preferred_datetime,
        )
        formatted_date = localized_dt.strftime('%d-%m-%Y %I:%M %p')
        machine_hindi = HINDI_MACHINE_LABELS.get(self.service_type, self.service_type)
        unit_hindi = HINDI_RATE_UNIT_LABELS.get(self.rate_unit, '')
        status_hindi = HINDI_STATUS_LABELS.get(self.state, self.state)

        field_parts = []
        if self.field_id:
            field_parts.append(self.field_id.name)
        if self.village_id:
            field_parts.append(self.village_id.name)
        field_label = ', '.join(field_parts) if field_parts else 'निर्दिष्ट खेत'
        if self.area_acres:
            field_label = f'{field_label} ({self.area_acres:.2f} एकड़)'

        lines = [
            f'नमस्ते {self.farmer_id.name} जी,',
            'धरती एग्री रेंटल्स में आपकी बुकिंग की जानकारी नीचे दी गई है:',
            f'• बुकिंग आईडी: {self.name}',
            f'• मशीन / सेवा: {machine_hindi}',
            f'• खेत व गांव: {field_label}',
            f'• तारीख व समय: {formatted_date}',
            f'• स्थिति: {status_hindi}',
            f'• दर: ₹{self.agreed_rate:,.0f} {unit_hindi}'.strip(),
        ]
        if self.is_group_booking:
            group_info = f'• समूह बुकिंग: {self.family_count} परिवार'
            if self.apply_group_rate:
                group_info += ' (समूह विशेष दर लागू)'
            lines.append(group_info)

        lines.append('किसी भी बदलाव के लिए कृपया बुकिंग डेस्क पर कॉल करें। धन्यवाद!')
        return '\n'.join(lines)

    def action_send_hindi_confirmation(self):
        for booking in self:
            message_text = booking._format_hindi_confirmation_message()
            now = fields.Datetime.now()
            booking.write({
                'last_hindi_message': message_text,
                'confirmation_sent': True,
                'confirmation_sent_at': now,
            })

            body_html = Markup(
                '<p><strong>Hindi Confirmation Sent to {farmer} ({phone})</strong></p>'
                '<div style="white-space: pre-line; background-color: #f8f9fa; '
                'border-left: 3px solid #28a745; padding: 8px 12px; border-radius: 4px;">'
                '{msg}</div>'
            ).format(
                farmer=booking.farmer_id.name,
                phone=booking.farmer_phone or _('No phone'),
                msg=message_text,
            )
            booking.message_post(
                body=body_html,
                subject=_('Hindi Booking Confirmation - %s', booking.name),
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Hindi Confirmation Logged'),
                'message': _('Confirmation message generated and logged in the Chatter.'),
                'type': 'success',
                'sticky': False,
            },
        }

    def action_open_call_note_wizard(self):
        self.ensure_one()
        return {
            'name': _('Log Follow-up Call Note'),
            'type': 'ir.actions.act_window',
            'res_model': 'agri.call.note.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_booking_id': self.id},
        }
