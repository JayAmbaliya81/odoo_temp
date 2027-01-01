from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AccountMove(models.Model):
    _inherit = 'account.move'

    agri_job_log_id = fields.Many2one(
        'agri.job.log',
        string='Agriculture Job',
        copy=False,
        ondelete='restrict',
    )
    agri_tool_rental_id = fields.Many2one(
        'agri.tool.rental',
        string='Agriculture Tool Rental',
        copy=False,
        ondelete='restrict',
    )
    agri_invoice_type = fields.Selection(
        [
            ('job', 'Machine Job'),
            ('tool_rental', 'Tool Rental'),
            ('other', 'Other'),
        ],
        string='Agriculture Invoice Type',
        default='other',
        copy=False,
    )
    agri_payment_mode = fields.Selection(
        [
            ('cash', 'Cash'),
            ('upi', 'UPI'),
            ('credit', 'Credit / Khata (Pay after Mandi Sale)'),
        ],
        string='Agri Payment Mode',
        default='credit',
        copy=False,
    )
    agri_reminder_count = fields.Integer(
        string='Reminders Logged',
        default=0,
        readonly=True,
        copy=False,
    )
    agri_last_reminder_date = fields.Date(
        string='Last Reminder Date',
        readonly=True,
        copy=False,
    )

    @api.constrains(
        'agri_job_log_id',
        'agri_tool_rental_id',
        'move_type',
        'partner_id',
    )
    def _check_agri_invoice_links(self):
        for rec in self:
            if rec.agri_job_log_id and rec.agri_tool_rental_id:
                raise ValidationError(
                    _('An invoice cannot be linked to both a job and a rental.')
                )

            if not (rec.agri_job_log_id or rec.agri_tool_rental_id):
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
                if rec.agri_tool_rental_id.state not in ('returned', 'damaged'):
                    raise ValidationError(
                        _('Tool rental must be returned or marked damaged before invoicing.')
                    )
                if rec.partner_id != rec.agri_tool_rental_id.farmer_id:
                    raise ValidationError(
                        _('Invoice customer must match the rental farmer.')
                    )

    def _get_zero_gst_tax(self, company):
        Tax = self.env['account.tax'].sudo()
        tax = Tax.search([
            ('company_id', '=', company.id),
            ('type_tax_use', '=', 'sale'),
            ('amount_type', '=', 'percent'),
            ('amount', '=', 0.0),
            ('active', '=', True),
        ], limit=1)
        if not tax:
            tax_group = self.env['account.tax.group'].sudo().search([
                ('company_id', 'in', [company.id, False]),
            ], limit=1)
            vals = {
                'name': '0% GST (Agri Exempt)',
                'type_tax_use': 'sale',
                'amount_type': 'percent',
                'amount': 0.0,
                'company_id': company.id,
            }
            if tax_group:
                vals['tax_group_id'] = tax_group.id
            tax = Tax.create(vals)
        return tax

    def _get_or_create_agri_service_product(self, name, list_price, tax):
        Product = self.env['product.product'].sudo()
        product = Product.search([
            ('name', '=', name),
            ('sale_ok', '=', True),
        ], limit=1)
        if not product:
            vals = {
                'name': name,
                'type': 'service',
                'sale_ok': True,
                'purchase_ok': False,
                'list_price': list_price,
            }
            if tax:
                vals['taxes_id'] = [Command.set([tax.id])]
            product = Product.create(vals)
        return product

    def _get_machine_type(self, job):
        if job.machine_type:
            return job.machine_type
        label = (job.machine_id.display_name or '').lower()
        if 'combine' in label or 'harvester' in label:
            return 'combine_harvester'
        if 'seed' in label or 'drill' in label:
            return 'seed_drill'
        return 'tractor_rotavator'

    def action_generate_agri_job_invoice(self):
        self.ensure_one()
        job = self.agri_job_log_id
        if not job:
            raise UserError(_('Please select an agriculture job first.'))
        if job.state != 'completed':
            raise UserError(_('Only completed jobs can be invoiced.'))

        domain = [
            ('agri_job_log_id', '=', job.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ]
        if isinstance(self.id, int):
            domain.append(('id', '!=', self.id))
        if self.search(domain, limit=1):
            raise UserError(_('An invoice already exists for this job.'))

        machine_type = self._get_machine_type(job)
        pricing = self.env['agri.machine.pricing'].search([
            ('active', '=', True),
            ('machine_type', '=', machine_type),
        ], limit=1)
        if not pricing:
            raise UserError(_('Active machine pricing configuration was not found for "%s".', machine_type))

        quantity = job.billable_hours if pricing.billing_unit == 'hour' else job.area_covered_acres
        if quantity <= 0:
            raise UserError(_('Job billing quantity must be greater than zero.'))

        company = job.company_id or self.env.company
        zero_gst = self._get_zero_gst_tax(company)
        product = pricing.product_id or self._get_or_create_agri_service_product(
            pricing.name, pricing.rate, zero_gst
        )

        invoice = self.create({
            'move_type': 'out_invoice',
            'partner_id': job.farmer_id.id,
            'company_id': company.id,
            'agri_job_log_id': job.id,
            'agri_invoice_type': 'job',
            'agri_payment_mode': 'credit',
            'invoice_line_ids': [Command.create({
                'product_id': product.id,
                'name': f'{pricing.name} ({job.name})',
                'quantity': quantity,
                'price_unit': pricing.rate,
                'tax_ids': [Command.set([zero_gst.id])] if zero_gst else [],
            })],
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_generate_agri_rental_invoice(self):
        self.ensure_one()
        rental = self.agri_tool_rental_id
        if not rental:
            raise UserError(_('Please select an agriculture tool rental first.'))
        if rental.state not in ('returned', 'damaged'):
            raise UserError(_('Only returned or damaged rentals can be invoiced.'))

        domain = [
            ('agri_tool_rental_id', '=', rental.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ]
        if isinstance(self.id, int):
            domain.append(('id', '!=', self.id))
        if self.search(domain, limit=1):
            raise UserError(_('An invoice already exists for this rental.'))

        company = rental.company_id or self.env.company
        zero_gst = self._get_zero_gst_tax(company)
        tax_cmd = [Command.set([zero_gst.id])] if zero_gst else []

        pricing = self.env['agri.machine.pricing'].search([
            ('active', '=', True),
            ('machine_type', '=', 'small_tools'),
        ], limit=1)
        rental_rate = pricing.rate if pricing else 300.0
        end_date = rental.actual_return_date or rental.expected_return_date
        rental_days = max(1, (end_date - rental.checkout_date).days + 1) if (rental.checkout_date and end_date) else 1

        rental_product = (
            pricing.product_id if (pricing and pricing.product_id) else
            self._get_or_create_agri_service_product(f'Tool Rental: {rental.tool_name}', rental_rate, zero_gst)
        )

        lines = [
            Command.create({
                'product_id': rental_product.id,
                'name': f'Tool Rental: {rental.tool_name} ({rental_days} day(s))',
                'quantity': rental_days,
                'price_unit': rental_rate,
                'tax_ids': tax_cmd,
            })
        ]

        if rental.late_fee > 0:
            lines.append(Command.create({
                'product_id': rental_product.id,
                'name': f'Late Return Fee ({rental.late_days} day(s))',
                'quantity': rental.late_days or 1,
                'price_unit': rental.daily_rate,
                'tax_ids': tax_cmd,
            }))

        if rental.damage_deduction > 0:
            lines.append(Command.create({
                'product_id': rental_product.id,
                'name': 'Damage Deduction',
                'quantity': 1,
                'price_unit': rental.damage_deduction,
                'tax_ids': tax_cmd,
            }))

        gross_total = (rental_days * rental_rate) + rental.late_fee + rental.damage_deduction
        if rental.deposit_amount > 0:
            applied_deposit = min(rental.deposit_amount, gross_total)
            refund_note = ''
            if rental.deposit_amount > gross_total:
                refund_note = f' (Refund due: {rental.deposit_amount - gross_total:.2f})'
            lines.append(Command.create({
                'product_id': rental_product.id,
                'name': f'Security Deposit Adjustment{refund_note}',
                'quantity': 1,
                'price_unit': -applied_deposit,
                'tax_ids': tax_cmd,
            }))

        invoice = self.create({
            'move_type': 'out_invoice',
            'partner_id': rental.farmer_id.id,
            'company_id': company.id,
            'agri_tool_rental_id': rental.id,
            'agri_invoice_type': 'tool_rental',
            'agri_payment_mode': 'credit',
            'invoice_line_ids': lines,
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_log_payment_reminder(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.move_type != 'out_invoice' or rec.state != 'posted':
                raise UserError(_('Payment reminders can only be logged for posted customer invoices.'))
            if rec.payment_state in ('paid', 'in_payment', 'reversed'):
                raise UserError(_('This invoice is already settled.'))
            rec.write({
                'agri_reminder_count': rec.agri_reminder_count + 1,
                'agri_last_reminder_date': today,
            })
            rec.message_post(
                body=_(
                    'Payment reminder #%(count)s logged for %(farmer)s. '
                    'Amount due: %(due).2f %(currency)s. Due date: %(due_date)s. '
                    'Mode: %(mode)s.',
                    count=rec.agri_reminder_count,
                    farmer=rec.partner_id.display_name,
                    due=rec.amount_residual,
                    currency=rec.currency_id.name,
                    due_date=rec.invoice_date_due or _('Not set'),
                    mode=dict(self._fields['agri_payment_mode'].selection).get(rec.agri_payment_mode, ''),
                )
            )
