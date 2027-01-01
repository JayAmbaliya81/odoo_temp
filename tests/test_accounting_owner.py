from datetime import date, timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestAccountingOwner(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.village = cls.env.ref('odoo_temp.village_07_kampel')
        cls.farmer = cls.env['res.partner'].create({
            'name': 'Harish Patidar',
            'is_farmer': True,
            'village_id': cls.village.id,
        })
        cls.operator = cls.env['hr.employee'].create({'name': 'Mahesh Operator'})
        cls.brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'John Deere'})
        cls.vmodel = cls.env['fleet.vehicle.model'].create({
            'name': 'W70 Harvester',
            'brand_id': cls.brand.id,
        })
        cls.machine = cls.env['fleet.vehicle'].create({
            'model_id': cls.vmodel.id,
            'license_plate': 'MP-09-AG-9001',
        })
        cls.staff_user = new_test_user(
            cls.env, login='agri_staff_test', groups='base.group_user'
        )
        cls.accountant_user = new_test_user(
            cls.env, login='agri_acct_test', groups='base.group_user,odoo_temp.group_agri_accountant'
        )

    def test_01_subsidy_security_and_workflow(self):
        # Regular user cannot create subsidy claims
        with self.assertRaises(AccessError):
            self.env['agri.subsidy.claim'].with_user(self.staff_user).create({
                'machine_name': 'Combine Harvester',
                'total_machine_cost': 2000000.0,
            })

        # Accountant can create and manage subsidy claim (default 40%)
        claim = self.env['agri.subsidy.claim'].with_user(self.accountant_user).create({
            'machine_id': self.machine.id,
            'machine_name': 'W70 Harvester',
            'total_machine_cost': 2000000.0,
        })
        self.assertTrue(claim.name.startswith('SUB/'))
        self.assertEqual(claim.subsidy_percentage, 40.0)
        self.assertEqual(claim.claim_amount, 800000.0)
        self.assertEqual(claim.pending_amount, 800000.0)

        # Direct status jump via write is blocked
        with self.assertRaises(UserError):
            claim.write({'status': 'received'})

        claim.action_submit()
        self.assertEqual(claim.status, 'submitted')
        self.assertTrue(claim.submission_date)

        # Core financial fields locked after submission
        with self.assertRaises(UserError):
            claim.write({'total_machine_cost': 1000000.0})

        # Cannot delete submitted claim
        with self.assertRaises(UserError):
            claim.unlink()

        # Staff user can read but not modify
        read_claim = claim.with_user(self.staff_user)
        self.assertEqual(read_claim.claim_amount, 800000.0)
        with self.assertRaises(AccessError):
            read_claim.write({'notes': 'Tamper attempt'})

        claim.action_approve()
        self.assertEqual(claim.status, 'approved')

        with self.assertRaises(ValidationError):
            claim.action_mark_received()

        claim.write({'received_amount': 500000.0})
        claim.action_mark_received()
        self.assertEqual(claim.status, 'received')
        self.assertEqual(claim.pending_amount, 300000.0)

    def test_02_unified_job_and_rental_invoicing_zero_gst(self):
        job = self.env['agri.job.log'].create({
            'farmer_id': self.farmer.id,
            'machine_id': self.machine.id,
            'machine_type': 'tractor_rotavator',
            'operator_id': self.operator.id,
            'work_date': date.today(),
            'start_hour_meter': 10.0,
            'end_hour_meter': 15.0,
            'downtime_hours': 1.0,
            'area_covered_acres': 2.0,
        })
        job.action_start_job()
        job.action_complete_job()

        action = job.action_create_invoice()
        inv = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(inv.partner_id, self.farmer)
        self.assertEqual(inv.amount_untaxed, 4000.0)  # 4 billable hours * 1000
        self.assertEqual(inv.amount_tax, 0.0)
        self.assertTrue(inv.invoice_line_ids.tax_ids)
        self.assertEqual(inv.invoice_line_ids.tax_ids.amount, 0.0)

        # Tool rental invoice (3 days * 300 + 300 late fee + 200 damage - 1000 deposit = 400)
        rental = self.env['agri.tool.rental'].create({
            'farmer_id': self.farmer.id,
            'tool_name': 'Power Sprayer',
            'checkout_date': date.today() - timedelta(days=2),
            'expected_return_date': date.today() - timedelta(days=1),
            'actual_return_date': date.today(),
            'damage_deduction': 200.0,
            'deposit_amount': 1000.0,
        })
        rental.action_mark_damaged()
        r_action = rental.action_create_invoice()
        r_inv = self.env['account.move'].browse(r_action['res_id'])
        self.assertEqual(r_inv.amount_tax, 0.0)
        self.assertEqual(r_inv.amount_untaxed, 400.0)  # (3 days * 300) + 300 late + 200 dmg - 1000 deposit

    def test_03_khata_and_operator_payout(self):
        entry = self.env['agri.khata.entry'].create({
            'farmer_id': self.farmer.id,
            'entry_type': 'charge',
            'amount': 4000.0,
            'payment_mode': 'credit',
        })
        self.assertEqual(entry.village_id, self.village)
        self.assertEqual(entry.signed_amount, 4000.0)
        entry.action_log_reminder()
        self.assertEqual(entry.reminder_count, 1)

        with self.assertRaises(ValidationError):
            self.env['agri.khata.entry'].create({
                'farmer_id': self.farmer.id,
                'entry_type': 'payment',
                'amount': 1000.0,
                'payment_mode': 'credit',
            })

        pay = self.env['agri.khata.entry'].create({
            'farmer_id': self.farmer.id,
            'entry_type': 'payment',
            'amount': 1500.0,
            'payment_mode': 'upi',
        })
        self.assertEqual(pay.signed_amount, -1500.0)
        self.assertEqual(self.farmer.agri_outstanding_balance, 2500.0)

        job = self.env['agri.job.log'].create({
            'farmer_id': self.farmer.id,
            'machine_id': self.machine.id,
            'operator_id': self.operator.id,
            'work_date': date.today(),
            'start_hour_meter': 0.0,
            'end_hour_meter': 6.0,
            'downtime_hours': 1.0,
        })
        job.action_start_job()
        job.action_complete_job()
        payout = self.env['agri.operator.payout'].with_user(self.accountant_user).create({
            'job_log_id': job.id,
            'hourly_rate': 250.0,
        })
        self.assertEqual(payout.billable_hours, 5.0)
        self.assertEqual(payout.total_payout, 1250.0)

    def test_04_owner_dashboard_export(self):
        dash = self.env['agri.owner.dashboard'].with_user(self.accountant_user).create({
            'period': 'season',
        })
        result = dash.action_export_excel()
        self.assertEqual(result['type'], 'ir.actions.act_url')
        self.assertIn('/web/content/', result['url'])
