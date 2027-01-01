from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AgriOperatorPayout(models.Model):
    _name = 'agri.operator.payout'
    _description = 'Agriculture Operator Payout'
    _order = 'work_date desc, id desc'

    name = fields.Char(
        string='Payout Reference',
        required=True,
        default='New',
        copy=False,
        readonly=True
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    job_log_id = fields.Many2one(
        'agri.job.log',
        string='Completed Job',
        required=True,
        ondelete='restrict',
        domain="[('state', '=', 'completed')]"
    )

    operator_id = fields.Many2one(
        'hr.employee',
        string='Operator',
        related='job_log_id.operator_id',
        store=True,
        readonly=True
    )

    work_date = fields.Date(
        string='Work Date',
        related='job_log_id.work_date',
        store=True,
        readonly=True
    )

    billable_hours = fields.Float(
        string='Verified Billable Hours',
        related='job_log_id.billable_hours',
        store=True,
        readonly=True
    )

    hourly_rate = fields.Monetary(
        string='Hourly Wage',
        required=True,
        default=200.0,
        currency_field='currency_id'
    )

    total_payout = fields.Monetary(
        string='Total Payout',
        compute='_compute_total_payout',
        store=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id
    )

    payment_status = fields.Selection(
        [
            ('draft', 'Draft'),
            ('approved', 'Approved'),
            ('paid', 'Paid'),
        ],
        string='Payment Status',
        default='draft',
        required=True
    )

    payment_date = fields.Date(string='Payment Date')
    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'agri.operator.payout'
                    ) or 'New'
                )
        return super().create(vals_list)

    @api.depends('billable_hours', 'hourly_rate')
    def _compute_total_payout(self):
        for rec in self:
            rec.total_payout = rec.billable_hours * rec.hourly_rate

    @api.constrains('job_log_id')
    def _check_completed_job(self):
        for rec in self:
            if rec.job_log_id and rec.job_log_id.state != 'completed':
                raise ValidationError(
                    _('Payout can only be created for completed jobs.')
                )

    @api.constrains('hourly_rate')
    def _check_hourly_rate(self):
        for rec in self:
            if rec.hourly_rate < 0:
                raise ValidationError(
                    _('Hourly wage cannot be negative.')
                )

    @api.constrains('payment_status', 'payment_date')
    def _check_payment_date(self):
        for rec in self:
            if rec.payment_status == 'paid' and not rec.payment_date:
                raise ValidationError(
                    _('Payment date is required before marking payout as paid.')
                )

    def action_approve(self):
        for rec in self:
            if rec.payment_status != 'draft':
                raise UserError(
                    _('Only draft payouts can be approved.')
                )
            rec.payment_status = 'approved'

    def action_mark_paid(self):
        for rec in self:
            if rec.payment_status != 'approved':
                raise UserError(
                    _('Only approved payouts can be marked as paid.')
                )
            if not rec.payment_date:
                rec.payment_date = fields.Date.context_today(rec)
            rec.payment_status = 'paid'
