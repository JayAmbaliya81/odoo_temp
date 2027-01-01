from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AgriSubsidyClaim(models.Model):
    _name = 'agri.subsidy.claim'
    _description = 'Agriculture Machinery Subsidy Claim'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'submission_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Claim Reference',
        required=True,
        default='New',
        copy=False,
        readonly=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    machine_id = fields.Many2one(
        'fleet.vehicle',
        string='Machine / Harvester',
        tracking=True,
        ondelete='restrict',
    )
    machine_name = fields.Char(
        string='Harvester / Machine Name',
        required=True,
        tracking=True,
    )
    scheme_name = fields.Char(
        string='Subsidy Scheme',
        default='SMAM / State Agri Subsidy',
        tracking=True,
    )
    government_reference = fields.Char(
        string='Govt. Application No.',
        copy=False,
        tracking=True,
    )
    total_machine_cost = fields.Monetary(
        string='Total Machine Cost',
        required=True,
        currency_field='currency_id',
        tracking=True,
    )
    subsidy_percentage = fields.Float(
        string='Subsidy Percentage (%)',
        default=40.0,
        required=True,
        tracking=True,
    )
    claim_amount = fields.Monetary(
        string='Claim Amount',
        compute='_compute_claim_amount',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    received_amount = fields.Monetary(
        string='Received Amount',
        default=0.0,
        currency_field='currency_id',
        tracking=True,
    )
    pending_amount = fields.Monetary(
        string='Pending Amount',
        compute='_compute_pending_amount',
        store=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    submission_date = fields.Date(
        string='Submission Date',
        tracking=True,
    )
    approval_date = fields.Date(
        string='Approval Date',
        tracking=True,
    )
    received_date = fields.Date(
        string='Received Date',
        tracking=True,
    )
    status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('received', 'Received'),
    ], string='Claim Status', default='draft', required=True, copy=False, tracking=True)
    notes = fields.Text(string='Notes / Remarks')

    _PROTECTED_AFTER_DRAFT = {
        'machine_id',
        'machine_name',
        'total_machine_cost',
        'subsidy_percentage',
        'currency_id',
        'company_id',
    }

    @api.onchange('machine_id')
    def _onchange_machine_id(self):
        if self.machine_id and not self.machine_name:
            self.machine_name = self.machine_id.display_name

    @api.depends('total_machine_cost', 'subsidy_percentage')
    def _compute_claim_amount(self):
        for record in self:
            record.claim_amount = (
                record.total_machine_cost *
                record.subsidy_percentage / 100.0
            )

    @api.depends('claim_amount', 'received_amount')
    def _compute_pending_amount(self):
        for record in self:
            record.pending_amount = (
                record.claim_amount - record.received_amount
            )

    @api.constrains('total_machine_cost', 'subsidy_percentage', 'received_amount')
    def _check_subsidy_amounts(self):
        for record in self:
            if record.total_machine_cost < 0:
                raise ValidationError(_('Machine cost cannot be negative.'))
            if not 0 <= record.subsidy_percentage <= 100:
                raise ValidationError(_('Subsidy percentage must be between 0 and 100.'))
            if record.received_amount < 0:
                raise ValidationError(_('Received amount cannot be negative.'))
            if record.received_amount > record.claim_amount:
                raise ValidationError(_('Received amount cannot exceed claim amount.'))

    @api.constrains('submission_date', 'approval_date', 'received_date')
    def _check_dates(self):
        for record in self:
            if record.submission_date and record.approval_date and record.approval_date < record.submission_date:
                raise ValidationError(_('Approval date cannot be earlier than submission date.'))
            if record.approval_date and record.received_date and record.received_date < record.approval_date:
                raise ValidationError(_('Received date cannot be earlier than approval date.'))
            if record.submission_date and record.received_date and record.received_date < record.submission_date:
                raise ValidationError(_('Received date cannot be earlier than submission date.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agri.subsidy.claim') or 'New'
            if vals.get('status') and vals['status'] != 'draft':
                raise UserError(_('Subsidy claims must be created in Draft status.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'status' in vals and not self.env.context.get('agri_subsidy_workflow'):
            raise UserError(_('Use the workflow buttons to change subsidy claim status.'))
        if self._PROTECTED_AFTER_DRAFT.intersection(vals):
            locked = self.filtered(lambda r: r.status != 'draft')
            if locked:
                raise UserError(_('Core claim details cannot be modified after submission.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda r: r.status != 'draft'):
            raise UserError(_('Only draft subsidy claims can be deleted.'))
        return super().unlink()

    def _set_status(self, vals):
        return self.with_context(agri_subsidy_workflow=True).write(vals)

    def action_submit(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.status != 'draft':
                raise UserError(_('Only draft claims can be submitted.'))
            if rec.total_machine_cost <= 0:
                raise ValidationError(_('Total machine cost must be greater than zero before submission.'))
            rec._set_status({
                'status': 'submitted',
                'submission_date': rec.submission_date or today,
            })

    def action_approve(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.status != 'submitted':
                raise UserError(_('Only submitted claims can be approved.'))
            rec._set_status({
                'status': 'approved',
                'approval_date': rec.approval_date or today,
            })

    def action_reject(self):
        for rec in self:
            if rec.status != 'submitted':
                raise UserError(_('Only submitted claims can be rejected.'))
            rec._set_status({'status': 'rejected'})

    def action_mark_received(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.status != 'approved':
                raise UserError(_('Only approved claims can be marked as received.'))
            if rec.received_amount <= 0:
                raise ValidationError(_('Enter the received subsidy amount before marking as received.'))
            rec._set_status({
                'status': 'received',
                'received_date': rec.received_date or today,
            })

    def action_reset_draft(self):
        for rec in self:
            if rec.status != 'rejected':
                raise UserError(_('Only rejected claims can be reset to draft.'))
            rec._set_status({
                'status': 'draft',
                'approval_date': False,
                'received_date': False,
            })
