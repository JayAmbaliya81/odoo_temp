from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AgriKhataEntry(models.Model):
    _name = 'agri.khata.entry'
    _description = 'Farmer Khata and Payment Ledger'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'entry_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Transaction Reference',
        required=True,
        default='New',
        copy=False,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    farmer_id = fields.Many2one(
        'res.partner',
        string='Farmer',
        required=True,
        domain="[('is_company', '=', False)]",
        tracking=True,
    )
    village_id = fields.Many2one(
        'dharti.village',
        string='Village',
        related='farmer_id.village_id',
        store=True,
        readonly=True,
        index=True,
    )
    entry_date = fields.Date(
        string='Transaction Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    entry_type = fields.Selection(
        [
            ('charge', 'Charge / Amount Due'),
            ('payment', 'Payment Received'),
        ],
        string='Transaction Type',
        required=True,
        default='charge',
        tracking=True,
    )
    amount = fields.Monetary(
        string='Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
    )
    signed_amount = fields.Monetary(
        string='Net Due Impact',
        compute='_compute_signed_amount',
        store=True,
        currency_field='currency_id',
        help='Positive for charges due, negative for payments received.',
    )
    payment_mode = fields.Selection(
        [
            ('cash', 'Cash'),
            ('upi', 'UPI'),
            ('credit', 'Credit (Khata / Mandi Sale)'),
        ],
        string='Payment Mode',
        required=True,
        default='cash',
        tracking=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    job_log_id = fields.Many2one(
        'agri.job.log',
        string='Related Job',
        ondelete='set null',
    )
    tool_rental_id = fields.Many2one(
        'agri.tool.rental',
        string='Related Tool Rental',
        ondelete='set null',
    )
    invoice_id = fields.Many2one(
        'account.move',
        string='Related Customer Invoice',
        domain="[('move_type', '=', 'out_invoice')]",
        ondelete='set null',
    )
    reference = fields.Char(
        string='Payment Reference',
        help='UPI transaction ID or other payment reference.',
    )
    reminder_count = fields.Integer(
        string='Reminders Logged',
        default=0,
        readonly=True,
        copy=False,
    )
    last_reminder_date = fields.Date(
        string='Last Reminder Date',
        readonly=True,
        copy=False,
    )
    notes = fields.Text(string='Notes')

    @api.depends('amount', 'entry_type')
    def _compute_signed_amount(self):
        for rec in self:
            rec.signed_amount = rec.amount if rec.entry_type == 'charge' else -rec.amount

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agri.khata.entry') or 'New'
        return super().create(vals_list)

    @api.constrains('amount')
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Transaction amount must be greater than zero.'))

    @api.constrains('entry_type', 'payment_mode')
    def _check_payment_mode(self):
        for rec in self:
            if rec.entry_type == 'payment' and rec.payment_mode == 'credit':
                raise ValidationError(_('Received payments must use Cash or UPI, not Credit.'))

    @api.constrains('invoice_id', 'farmer_id')
    def _check_invoice_farmer(self):
        for rec in self:
            if rec.invoice_id and rec.invoice_id.partner_id != rec.farmer_id:
                raise ValidationError(_('Invoice customer must match the selected farmer.'))

    def action_log_reminder(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.write({
                'reminder_count': rec.reminder_count + 1,
                'last_reminder_date': today,
            })
            rec.message_post(
                body=_(
                    'Khata payment reminder #%(count)s logged for %(farmer)s (%(village)s). '
                    'Entry: %(ref)s, Amount: %(amount).2f %(currency)s.',
                    count=rec.reminder_count,
                    farmer=rec.farmer_id.display_name,
                    village=rec.village_id.display_name or _('No village'),
                    ref=rec.name,
                    amount=rec.amount,
                    currency=rec.currency_id.name,
                )
            )


class ResPartner(models.Model):
    _inherit = 'res.partner'

    agri_khata_entry_ids = fields.One2many(
        'agri.khata.entry',
        'farmer_id',
        string='Agriculture Khata Entries',
    )
    agri_currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_agri_balances',
    )
    agri_total_charges = fields.Monetary(
        string='Agriculture Total Charges',
        compute='_compute_agri_balances',
        currency_field='agri_currency_id',
    )
    agri_total_payments = fields.Monetary(
        string='Agriculture Total Payments',
        compute='_compute_agri_balances',
        currency_field='agri_currency_id',
    )
    agri_outstanding_balance = fields.Monetary(
        string='Agriculture Outstanding Balance',
        compute='_compute_agri_balances',
        currency_field='agri_currency_id',
    )

    @api.depends(
        'agri_khata_entry_ids.amount',
        'agri_khata_entry_ids.entry_type',
        'agri_khata_entry_ids.currency_id',
    )
    def _compute_agri_balances(self):
        for partner in self:
            entries = partner.agri_khata_entry_ids
            charges = sum(entries.filtered(lambda e: e.entry_type == 'charge').mapped('amount'))
            payments = sum(entries.filtered(lambda e: e.entry_type == 'payment').mapped('amount'))
            partner.agri_total_charges = charges
            partner.agri_total_payments = payments
            partner.agri_outstanding_balance = charges - payments
            partner.agri_currency_id = self.env.company.currency_id
