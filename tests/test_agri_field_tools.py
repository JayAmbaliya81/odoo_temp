from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestAgriFieldTools(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.farmer = cls.env['res.partner'].create({'name': 'Ramesh Patel'})
        cls.operator = cls.env['hr.employee'].create({'name': 'Suresh Kumar'})
        cls.brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'Mahindra'})
        cls.vehicle_model = cls.env['fleet.vehicle.model'].create({
            'name': '575 DI',
            'brand_id': cls.brand.id,
        })
        cls.machine = cls.env['fleet.vehicle'].create({
            'model_id': cls.vehicle_model.id,
            'license_plate': 'GJ-01-AG-1234',
        })

    def _create_job_log(self, **kwargs):
        vals = {
            'farmer_id': self.farmer.id,
            'machine_id': self.machine.id,
            'operator_id': self.operator.id,
            'work_date': date(2027, 1, 1),
            'start_hour_meter': 100.0,
            'end_hour_meter': 105.0,
            'downtime_hours': 1.0,
            'area_covered_acres': 3.5,
        }
        vals.update(kwargs)
        return self.env['agri.job.log'].create(vals)

    def test_01_job_log_hours_and_workflow(self):
        job = self._create_job_log()
        self.assertTrue(job.name.startswith('JOB/'))
        self.assertEqual(job.state, 'draft')
        self.assertEqual(job.total_engine_hours, 5.0)
        self.assertEqual(job.billable_hours, 4.0)

        job.action_start_job()
        self.assertEqual(job.state, 'in_progress')

        job.farmer_confirmed = True
        job.action_complete_job()
        self.assertEqual(job.state, 'completed')
        self.assertTrue(job.farmer_confirmed)

    def test_02_job_log_validations(self):
        with self.assertRaises(ValidationError):
            self._create_job_log(start_hour_meter=105.0, end_hour_meter=100.0, downtime_hours=0.0)

        with self.assertRaises(ValidationError):
            self._create_job_log(start_hour_meter=100.0, end_hour_meter=105.0, downtime_hours=-1.0)

        with self.assertRaises(ValidationError):
            self._create_job_log(start_hour_meter=100.0, end_hour_meter=105.0, downtime_hours=6.0)

    def test_03_diesel_log_standalone_and_on_job(self):
        diesel = self.env['agri.diesel.log'].create({
            'date': date(2027, 1, 1),
            'machine_id': self.machine.id,
            'liters': 25.0,
            'cost': 2300.0,
            'hour_meter_reading': 102.0,
        })
        self.assertTrue(diesel.name.startswith('DSL/'))
        self.assertEqual(diesel.liters, 25.0)

        job = self._create_job_log()
        job_diesel = self.env['agri.diesel.log'].create({
            'date': date(2027, 1, 1),
            'machine_id': self.machine.id,
            'job_log_id': job.id,
            'liters': 15.0,
            'cost': 1380.0,
        })
        self.assertIn(job_diesel, job.diesel_log_ids)

        with self.assertRaises(ValidationError):
            self.env['agri.diesel.log'].create({
                'date': date(2027, 1, 1),
                'machine_id': self.machine.id,
                'liters': -5.0,
            })

    def test_04_tool_rental_settlement_cases(self):
        # Case A: Returned on time, no damage
        rental_a = self.env['agri.tool.rental'].create({
            'farmer_id': self.farmer.id,
            'tool_name': 'Brush Cutter',
            'checkout_date': date(2027, 1, 1),
            'expected_return_date': date(2027, 1, 3),
            'actual_return_date': date(2027, 1, 3),
        })
        self.assertTrue(rental_a.name.startswith('TRL/'))
        self.assertEqual(rental_a.late_days, 0)
        self.assertEqual(rental_a.late_fee, 0.0)
        self.assertEqual(rental_a.refund_amount, 1000.0)
        self.assertEqual(rental_a.extra_amount_due, 0.0)

        # Case B: Returned 3 days late (late_fee=900), damage_deduction=200
        rental_b = self.env['agri.tool.rental'].create({
            'farmer_id': self.farmer.id,
            'tool_name': 'Power Sprayer',
            'checkout_date': date(2027, 1, 1),
            'expected_return_date': date(2027, 1, 3),
            'actual_return_date': date(2027, 1, 6),
            'damage_deduction': 200.0,
        })
        self.assertEqual(rental_b.late_days, 3)
        self.assertEqual(rental_b.late_fee, 900.0)
        self.assertEqual(rental_b.refund_amount, 0.0)
        self.assertEqual(rental_b.extra_amount_due, 100.0)

        # Case C: Returned 1 day late (late_fee=300), damage_deduction=200
        rental_c = self.env['agri.tool.rental'].create({
            'farmer_id': self.farmer.id,
            'tool_name': 'Chaff Cutter',
            'checkout_date': date(2027, 1, 1),
            'expected_return_date': date(2027, 1, 3),
            'actual_return_date': date(2027, 1, 4),
            'damage_deduction': 200.0,
        })
        self.assertEqual(rental_c.late_days, 1)
        self.assertEqual(rental_c.late_fee, 300.0)
        self.assertEqual(rental_c.refund_amount, 500.0)
        self.assertEqual(rental_c.extra_amount_due, 0.0)

    def test_05_tool_rental_workflow_and_validations(self):
        rental_ret = self.env['agri.tool.rental'].create({
            'farmer_id': self.farmer.id,
            'tool_name': 'Seed Drill',
            'checkout_date': date(2027, 1, 1),
            'expected_return_date': date(2027, 1, 5),
        })
        self.assertEqual(rental_ret.state, 'rented')
        rental_ret.action_mark_returned()
        self.assertEqual(rental_ret.state, 'returned')
        self.assertTrue(rental_ret.actual_return_date)

        rental_dmg = self.env['agri.tool.rental'].create({
            'farmer_id': self.farmer.id,
            'tool_name': 'Manual Weeder',
            'checkout_date': date(2027, 1, 1),
            'expected_return_date': date(2027, 1, 5),
        })
        rental_dmg.action_mark_damaged()
        self.assertEqual(rental_dmg.state, 'damaged')
        self.assertTrue(rental_dmg.actual_return_date)

        with self.assertRaises(ValidationError):
            self.env['agri.tool.rental'].create({
                'farmer_id': self.farmer.id,
                'tool_name': 'Hoe',
                'checkout_date': date(2027, 1, 5),
                'expected_return_date': date(2027, 1, 3),
            })

        with self.assertRaises(ValidationError):
            self.env['agri.tool.rental'].create({
                'farmer_id': self.farmer.id,
                'tool_name': 'Hoe',
                'checkout_date': date(2027, 1, 5),
                'expected_return_date': date(2027, 1, 7),
                'actual_return_date': date(2027, 1, 2),
            })

        with self.assertRaises(ValidationError):
            self.env['agri.tool.rental'].create({
                'farmer_id': self.farmer.id,
                'tool_name': 'Hoe',
                'checkout_date': date(2027, 1, 1),
                'expected_return_date': date(2027, 1, 3),
                'damage_deduction': -50.0,
            })
