from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountMove(models.Model):
    _inherit = 'account.move'

    agri_job_log_id = fields.Many2one(
        'agri.job.log',
        string='Agriculture Job',
        copy=False,
        ondelete='restrict'
    )

    agri_tool_rental_id = fields.Many2one(
        'agri.tool.rental',
        string='Agriculture Tool Rental',
        copy=False,
        ondelete='restrict'
    )

    agri_invoice_type = fields.Selection(
        [
            ('job', 'Machine Job'),
            ('tool_rental', 'Tool Rental'),
            ('other', 'Other'),
        ],
        string='Agriculture Invoice Type',
        default='other',
        copy=False
    )

    @api.constrains(
        'agri_job_log_id',
        'agri_tool_rental_id',
        'move_type',
        'partner_id'
    )
    def _check_agri_invoice_links(self):
        for rec in self:
            if not (
                rec.agri_job_log_id or rec.agri_tool_rental_id
            ):
                continue

            if rec.move_type != 'out_invoice':
                raise ValidationError(
                    _('Agriculture records can only be linked to customer invoices.')
                )

            if rec.agri_job_log_id:
                if rec.agri_job_log_id.state != 'completed':
                    raise ValidationError(
                        _('Only completed jobs can be invoiced.')
                    )

                if rec.partner_id != rec.agri_job_log_id.farmer_id:
                    raise ValidationError(
                        _('Invoice customer must match the job farmer.')
                    )

            if rec.agri_tool_rental_id:
                if rec.agri_tool_rental_id.state not in (
                    'returned', 'damaged'
                ):
                    raise ValidationError(
                        _('Tool rental must be returned or marked damaged before invoicing.')
                    )

                if rec.partner_id != rec.agri_tool_rental_id.farmer_id:
                    raise ValidationError(
                        _('Invoice customer must match the rental farmer.')
                    )
