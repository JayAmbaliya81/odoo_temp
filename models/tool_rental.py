from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AgriToolRental(models.Model):
    _name = 'agri.tool.rental'
    _description = 'Small Tools Rental'
    _order = 'checkout_date desc, id desc'

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    farmer_id = fields.Many2one('res.partner', string='Farmer', required=True)
    tool_name = fields.Char(string='Tool Name', required=True)
    state = fields.Selection(
        [
            ('rented', 'Rented'),
            ('returned', 'Returned'),
            ('damaged', 'Damaged'),
        ],
        string='Status',
        default='rented',
        required=True,
    )

    checkout_date = fields.Date(
        string='Checkout Date',
        required=True,
        default=fields.Date.context_today,
    )
    expected_return_date = fields.Date(string='Expected Return Date', required=True)
    actual_return_date = fields.Date(string='Actual Return Date')

    daily_rate = fields.Float(string='Daily Late Rate (₹)', default=300.0)
    deposit_amount = fields.Float(string='Deposit Amount (₹)', default=1000.0)
    damage_deduction = fields.Float(string='Damage Deduction (₹)', default=0.0)

    late_days = fields.Integer(
        string='Late Days',
        compute='_compute_amounts',
        store=True,
    )
    late_fee = fields.Float(
        string='Late Fee (₹)',
        compute='_compute_amounts',
        store=True,
    )
    refund_amount = fields.Float(
        string='Refund Amount (₹)',
        compute='_compute_amounts',
        store=True,
    )
    extra_amount_due = fields.Float(
        string='Extra Amount Due (₹)',
        compute='_compute_amounts',
        store=True,
    )

    condition_out = fields.Text(string='Condition at Checkout')
    condition_in = fields.Text(string='Condition at Return')
    invoice_ids = fields.One2many('account.move', 'agri_tool_rental_id', string='Customer Invoices')
    invoice_count = fields.Integer(string='Invoices', compute='_compute_invoice_count')

    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.invoice_ids.filtered(lambda m: m.state != 'cancel'))

    @api.depends(
        'expected_return_date',
        'actual_return_date',
        'daily_rate',
        'deposit_amount',
        'damage_deduction',
    )
    def _compute_amounts(self):
        for rec in self:
            if rec.actual_return_date and rec.expected_return_date:
                late_days = max(0, (rec.actual_return_date - rec.expected_return_date).days)
            else:
                late_days = 0
            late_fee = late_days * rec.daily_rate
            total_deduction = late_fee + rec.damage_deduction
            rec.late_days = late_days
            rec.late_fee = late_fee
            rec.refund_amount = max(0.0, rec.deposit_amount - total_deduction)
            rec.extra_amount_due = max(0.0, total_deduction - rec.deposit_amount)

    @api.constrains(
        'daily_rate',
        'deposit_amount',
        'damage_deduction',
        'checkout_date',
        'expected_return_date',
        'actual_return_date',
    )
    def _check_rental_values(self):
        for rec in self:
            if rec.daily_rate < 0 or rec.deposit_amount < 0 or rec.damage_deduction < 0:
                raise ValidationError(
                    _('Daily rate, deposit amount, and damage deduction cannot be negative.')
                )
            if rec.expected_return_date and rec.checkout_date and rec.expected_return_date < rec.checkout_date:
                raise ValidationError(_('Expected return date cannot be earlier than checkout date.'))
            if rec.actual_return_date and rec.checkout_date and rec.actual_return_date < rec.checkout_date:
                raise ValidationError(_('Actual return date cannot be earlier than checkout date.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agri.tool.rental') or 'New'
        return super().create(vals_list)

    def action_mark_returned(self):
        today = fields.Date.context_today(self)
        for rec in self:
            vals = {'state': 'returned'}
            if not rec.actual_return_date:
                vals['actual_return_date'] = today
            rec.write(vals)

    def action_mark_damaged(self):
        today = fields.Date.context_today(self)
        for rec in self:
            vals = {'state': 'damaged'}
            if not rec.actual_return_date:
                vals['actual_return_date'] = today
            rec.write(vals)

    def action_create_invoice(self):
        self.ensure_one()
        move_helper = self.env['account.move'].new({
            'move_type': 'out_invoice',
            'partner_id': self.farmer_id.id,
            'company_id': self.company_id.id,
            'agri_tool_rental_id': self.id,
        })
        return move_helper.action_generate_agri_rental_invoice()

    def action_view_invoices(self):
        self.ensure_one()
        invoices = self.invoice_ids.filtered(lambda m: m.state != 'cancel')
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Rental Invoices'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('agri_tool_rental_id', '=', self.id)],
            'context': {'default_move_type': 'out_invoice'},
        }
        if len(invoices) == 1:
            action.update({'view_mode': 'form', 'res_id': invoices.id})
        return action
