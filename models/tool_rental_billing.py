from odoo import api, fields, models


class AgriToolRentalBilling(models.Model):
    _inherit = 'agri.tool.rental'

    rental_days = fields.Integer(
        string='Rental Days',
        compute='_compute_agri_rental_amounts',
        store=True,
    )

    rental_charge = fields.Float(
        string='Basic Rental Charge (₹)',
        compute='_compute_agri_rental_amounts',
        store=True,
    )

    total_charge = fields.Float(
        string='Total Rental Bill (₹)',
        compute='_compute_agri_rental_amounts',
        store=True,
    )

    @api.depends(
        'checkout_date',
        'expected_return_date',
        'actual_return_date',
        'daily_rate',
        'deposit_amount',
        'damage_deduction',
    )
    def _compute_agri_rental_amounts(self):
        for rec in self:
            end_date = (
                rec.actual_return_date
                or rec.expected_return_date
            )

            rental_days = 0
            if rec.checkout_date and end_date:
                rental_days = max(
                    1,
                    (end_date - rec.checkout_date).days + 1
                )

            late_days = 0
            if rec.actual_return_date and rec.expected_return_date:
                late_days = max(
                    0,
                    (
                        rec.actual_return_date
                        - rec.expected_return_date
                    ).days
                )

            rental_charge = rental_days * rec.daily_rate
            late_fee = late_days * rec.daily_rate

            total_charge = (
                rental_charge
                + late_fee
                + rec.damage_deduction
            )

            rec.rental_days = rental_days
            rec.rental_charge = rental_charge
            rec.late_days = late_days
            rec.late_fee = late_fee
            rec.total_charge = total_charge

            rec.refund_amount = max(
                0.0,
                rec.deposit_amount - total_charge
            )

            rec.extra_amount_due = max(
                0.0,
                total_charge - rec.deposit_amount
            )
