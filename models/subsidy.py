from odoo import models, fields, api
from odoo.exceptions import ValidationError


class AgriSubsidyClaim(models.Model):
    _name = 'agri.subsidy.claim'
    _description = 'Agriculture Machinery Subsidy Claim'
    _order = 'submission_date desc'

    name = fields.Char(
        string='Claim Reference',
        required=True,
        default='New',
        copy=False
    )

    machine_name = fields.Char(
        string='Harvester Name',
        required=True
    )

    total_machine_cost = fields.Monetary(
        string='Total Machine Cost',
        required=True,
        currency_field='currency_id'
    )

    subsidy_percentage = fields.Float(
        string='Subsidy Percentage',
        default=40.0,
        required=True
    )

    claim_amount = fields.Monetary(
        string='Claim Amount',
        compute='_compute_claim_amount',
        store=True,
        currency_field='currency_id'
    )

    received_amount = fields.Monetary(
        string='Received Amount',
        default=0.0,
        currency_field='currency_id'
    )

    pending_amount = fields.Monetary(
        string='Pending Amount',
        compute='_compute_pending_amount',
        store=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )

    submission_date = fields.Date(
        string='Submission Date'
    )

    status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('received', 'Received'),
    ], string='Claim Status', default='draft', required=True)

    @api.depends('total_machine_cost', 'subsidy_percentage')
    def _compute_claim_amount(self):
        for record in self:
            record.claim_amount = (
                record.total_machine_cost *
                record.subsidy_percentage / 100
            )

    @api.depends('claim_amount', 'received_amount')
    def _compute_pending_amount(self):
        for record in self:
            record.pending_amount = (
                record.claim_amount - record.received_amount
            )

    @api.constrains('total_machine_cost', 'subsidy_percentage',
                    'received_amount')
    def _check_subsidy_amounts(self):
        for record in self:
            if record.total_machine_cost < 0:
                raise ValidationError(
                    'Machine cost cannot be negative.'
                )

            if not 0 <= record.subsidy_percentage <= 100:
                raise ValidationError(
                    'Subsidy percentage must be between 0 and 100.'
                )

            if record.received_amount < 0:
                raise ValidationError(
                    'Received amount cannot be negative.'
                )

            if record.received_amount > record.claim_amount:
                raise ValidationError(
                    'Received amount cannot exceed claim amount.'
                )
