from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Agriculture invoice references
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

    # Validate agriculture invoice references
    @api.constrains(
        'agri_job_log_id',
        'agri_tool_rental_id',
        'move_type',
        'partner_id'
    )
    def _check_agri_invoice_links(self):
        for rec in self:

            if rec.agri_job_log_id and rec.agri_tool_rental_id:
                raise ValidationError(
                    _('An invoice cannot be linked to both a job and a rental.')
                )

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

    # Generate invoice for completed machine job
    def action_generate_agri_job_invoice(self):
        self.ensure_one()

        job = self.agri_job_log_id

        if not job:
            raise UserError(
                _('Please select an agriculture job first.')
            )

        if job.state != 'completed':
            raise UserError(
                _('Only completed jobs can be invoiced.')
            )

        existing = self.search([
            ('agri_job_log_id', '=', job.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
            ('id', '!=', self.id),
        ], limit=1)

        if existing:
            raise UserError(
                _('An invoice already exists for this job.')
            )

        machine_type = self._get_machine_type(job)

        pricing = self.env['agri.machine.pricing'].search([
            ('active', '=', True),
            ('machine_type', '=', machine_type),
        ], limit=1)

        if not pricing:
            raise UserError(
                _('Machine pricing configuration not found.')
            )

        if pricing.billing_unit == 'hour':
            quantity = job.billable_hours
        else:
            quantity = job.area_covered_acres

        if quantity <= 0:
            raise UserError(
                _('Job billing quantity must be greater than zero.')
            )

        product = self.env['product.product'].search([
            ('name', '=', pricing.name),
            ('sale_ok', '=', True),
        ], limit=1)

        if not product:
            raise UserError(
                _('Create a saleable service product named "%s" first.')
                % pricing.name
            )

        invoice = self.create({
            'move_type': 'out_invoice',
            'partner_id': job.farmer_id.id,
            'agri_job_log_id': job.id,
            'agri_invoice_type': 'job',
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'name': pricing.name,
                'quantity': quantity,
                'price_unit': pricing.rate,
            })],
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # Machine type mapping
    def _get_machine_type(self, job):
        raise UserError(
            _(
                'Machine type mapping is not configured yet. '
                'Connect this method to the actual machine model field '
                'during Person 2 integration.'
            )
        )

    # Generate invoice for returned or damaged tool rental
    def action_generate_agri_rental_invoice(self):
        self.ensure_one()

        rental = self.agri_tool_rental_id

        if not rental:
            raise UserError(
                _('Please select an agriculture tool rental first.')
            )

        if rental.state not in ('returned', 'damaged'):
            raise UserError(
                _('Only returned or damaged rentals can be invoiced.')
            )

        existing = self.search([
            ('agri_tool_rental_id', '=', rental.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
            ('id', '!=', self.id),
        ], limit=1)

        if existing:
            raise UserError(
                _('An invoice already exists for this rental.')
            )

        total_due = rental.extra_amount_due

        if total_due <= 0:
            raise UserError(
                _(
                    'No additional amount is due. '
                    'The deposit covers the rental bill or a refund is due.'
                )
            )

        product = self.env['product.product'].search([
            ('name', '=', rental.tool_name),
            ('sale_ok', '=', True),
        ], limit=1)

        if not product:
            raise UserError(
                _('Create a saleable service product named "%s" first.')
                % rental.tool_name
            )

        invoice = self.create({
            'move_type': 'out_invoice',
            'partner_id': rental.farmer_id.id,
            'agri_tool_rental_id': rental.id,
            'agri_invoice_type': 'tool_rental',
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'name': 'Tool Rental: %s' % rental.tool_name,
                'quantity': 1,
                'price_unit': total_due,
            })],
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }
