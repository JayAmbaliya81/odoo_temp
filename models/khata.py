from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AgriKhataEntry(models.Model):
    _name = 'agri.khata.entry'
    _description = 'Farmer Khata and Payment Ledger'
    _order = 'entry_date desc, id desc'

    name = fields.Char(
        string='Transaction Reference',
        required=True,
        default='New',
        copy=False,
        readonly=True
    )

    farmer_id = fields.Many2one(
        'res.partner',
        string='Farmer',
        required=True,
        domain="[('is_company', '=', False)]"
    )

    entry_date = fields.Date(
        string='Transaction Date',
        required=True,
        default=fields.Date.context_today
    )

    entry_type = fields.Selection(
        [
            ('charge', 'Charge / Amount Due'),
            ('payment', 'Payment Received')
        ],
        string='Transaction Type',
        required=True,
        default='charge'
    )

    amount = fields.Monetary(
        string='Amount',
        required=True,
        currency_field='currency_id'
    )

    payment_mode = fields.Selection(
        [
            ('cash', 'Cash'),
            ('upi', 'UPI'),
            ('credit', 'Credit')
        ],
        string='Payment Mode',
        required=True,
        default='cash'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id
    )

    job_log_id = fields.Many2one(
        'agri.job.log',
        string='Related Job',
        ondelete='set null'
    )

    tool_rental_id = fields.Many2one(
        'agri.tool.rental',
        string='Related Tool Rental',
        ondelete='set null'
    )

    invoice_id = fields.Many2one(
        'account.move',
        string='Related Customer Invoice',
        domain="[('move_type', '=', 'out_invoice')]",
        ondelete='set null'
    )

    reference = fields.Char(
        string='Payment Reference',
        help='UPI transaction ID or other payment reference.'
    )

    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'agri.khata.entry'
                    ) or 'New'
                )
        return super().create(vals_list)

    @api.constrains('amount')
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(
                    _('Transaction amount must be greater than zero.')
                )

    @api.constrains('entry_type', 'payment_mode')
    def _check_payment_mode(self):
        for rec in self:
            if (
                rec.entry_type == 'payment'
                and rec.payment_mode == 'credit'
            ):
                raise ValidationError(
                    _('Received payments must use Cash or UPI, not Credit.')
                )

    @api.constrains('invoice_id', 'farmer_id')
    def _check_invoice_farmer(self):
        for rec in self:
            if (
                rec.invoice_id
                and rec.invoice_id.partner_id != rec.farmer_id
            ):
                raise ValidationError(
                    _('Invoice customer must match the selected farmer.')
                )


class ResPartner(models.Model):
    _inherit = 'res.partner'

    agri_khata_entry_ids = fields.One2many(
        'agri.khata.entry',
        'farmer_id',
        string='Agriculture Khata Entries'
    )

    agri_currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_agri_balances'
    )

    agri_total_charges = fields.Monetary(
        string='Agriculture Total Charges',
        compute='_compute_agri_balances',
        currency_field='agri_currency_id'
    )

    agri_total_payments = fields.Monetary(
        string='Agriculture Total Payments',
        compute='_compute_agri_balances',
        currency_field='agri_currency_id'
    )

    agri_outstanding_balance = fields.Monetary(
        string='Agriculture Outstanding Balance',
        compute='_compute_agri_balances',
        currency_field='agri_currency_id'
    )

    @api.depends(
        'agri_khata_entry_ids.amount',
        'agri_khata_entry_ids.entry_type',
        'agri_khata_entry_ids.currency_id'
    )
    def _compute_agri_balances(self):
        for partner in self:
            entries = partner.agri_khata_entry_ids

            charges = sum(
                entries.filtered(
                    lambda entry: entry.entry_type == 'charge'
                ).mapped('amount')
            )

            payments = sum(
                entries.filtered(
                    lambda entry: entry.entry_type == 'payment'
                ).mapped('amount')
            )

            partner.agri_total_charges = charges
            partner.agri_total_payments = payments
            partner.agri_outstanding_balance = charges - payments
            partner.agri_currency_id = self.env.company.currency_id
