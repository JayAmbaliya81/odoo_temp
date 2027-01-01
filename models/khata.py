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
        copy=False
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
            ('payment', 'Payment Received'),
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
            ('credit', 'Credit'),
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

    # Optional connection with Person 3 Job Log
    job_log_id = fields.Many2one(
        'agri.job.log',
        string='Related Job',
        ondelete='set null'
    )

    # Optional connection with Person 3 Tool Rental
    tool_rental_id = fields.Many2one(
        'agri.tool.rental',
        string='Related Tool Rental',
        ondelete='set null'
    )

    # Optional connection with Odoo Accounting Invoice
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
            if rec.entry_type == 'payment' and rec.payment_mode == 'credit':
                raise ValidationError(
                    _('A received payment must use Cash or UPI, not Credit.')
                )
