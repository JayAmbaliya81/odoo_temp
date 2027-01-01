from datetime import datetime, timedelta
from odoo.tests.common import TransactionCase, new_test_user
from odoo.exceptions import AccessError, UserError, ValidationError


class TestDispatch(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.farmer = env['res.partner'].create({'name': 'Test Farmer', 'is_farmer': True})
        cls.v1 = env.ref('odoo_temp.village_07_kampel')
        cls.v2 = env.ref('odoo_temp.village_04_sanwer')
        cls.team = env['maintenance.team'].create({'name': 'Dispatch Test Mechanics'})
        cls.op1, cls.op2 = env['hr.employee'].create([
            {'name': 'Dispatch Test Operator 1', 'agri_is_operator': True},
            {'name': 'Dispatch Test Operator 2', 'agri_is_operator': True}])
        def eq(code, cat):
            return env['agri.equipment'].create({'name': code, 'code': code, 'category': cat,
                'mechanic_id': env.user.id, 'maintenance_team_id': cls.team.id})
        cls.tr1, cls.tr2 = eq('TEST-TR1', 'tractor'), eq('TEST-TR2', 'tractor')
        cls.dr1, cls.dr2 = eq('TEST-SD1', 'seed_drill'), eq('TEST-SD2', 'seed_drill')
        cls.combine = eq('TEST-CH1', 'combine')
        cls.start = datetime(2030, 6, 1, 3, 30)

    def job(self, **kw):
        vals = dict(name='Test booking', farmer_id=self.farmer.id, village_id=self.v1.id,
                    service='seed_drill', machine_id=self.tr1.id, implement_id=self.dr1.id,
                    operator_id=self.op1.id, start_at=self.start, end_at=self.start+timedelta(hours=2))
        vals.update(kw)
        return self.env['agri.schedule'].create(vals)

    def assert_blocked(self, job):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            job.action_schedule()

    def test_all_resource_conflicts(self):
        self.job().action_schedule()
        self.assert_blocked(self.job(implement_id=self.dr2.id, operator_id=self.op2.id))
        self.assert_blocked(self.job(machine_id=self.tr2.id, operator_id=self.op2.id))
        self.assert_blocked(self.job(machine_id=self.tr2.id, implement_id=self.dr2.id))
        self.job(machine_id=self.tr2.id, implement_id=self.dr2.id, operator_id=self.op2.id).action_schedule()

    def test_travel(self):
        self.job().action_schedule()
        end = self.start + timedelta(hours=2)
        self.assert_blocked(self.job(village_id=self.v2.id, start_at=end+timedelta(minutes=15), end_at=end+timedelta(hours=1)))
        self.job(village_id=self.v2.id, start_at=end+timedelta(minutes=45), end_at=end+timedelta(hours=2)).action_schedule()

    def test_same_village_adjacent(self):
        self.job().action_schedule()
        end = self.start + timedelta(hours=2)
        self.job(start_at=end, end_at=end+timedelta(hours=1)).action_schedule()

    def test_rain_and_availability(self):
        job = self.job(); job.action_schedule(); stamp = job.booking_at
        job.action_rain_delay()
        self.assertEqual(job.state, 'rain')
        self.assertEqual(job.booking_at, stamp)
        wizard = self.env['agri.reschedule.wizard'].create({'schedule_id': job.id, 'new_start': self.start+timedelta(days=1), 'duration_hours': 2})
        wizard.action_apply()
        self.assertEqual(job.state, 'planned')
        self.assertEqual(job.booking_at, stamp)
        self.op1.write({'agri_availability': 'own_field'})
        self.assertEqual(job.state, 'blocked')
        self.assert_blocked(job)

    def test_service_due_and_completion(self):
        self.tr1.write({'engine_hours': 249})
        self.tr1.write({'engine_hours': 250})
        self.tr1.write({'engine_hours': 251})
        req = self.tr1.request_ids.filtered(lambda r: r.agri_kind == 'service')
        self.assertEqual(len(req), 1)
        self.assertTrue(self.tr1.service_due)
        req.action_agri_done()
        self.assertEqual(self.tr1.last_service_hours, 251)
        self.assertFalse(self.tr1.service_due)

    def test_breakdown(self):
        job = self.job(); job.action_schedule()
        self.tr1.action_report_breakdown()
        self.assertEqual(job.state, 'blocked')
        self.assertTrue(job.farmer_notice_pending)
        req = self.tr1.request_ids.filtered(lambda r: r.agri_kind == 'breakdown')
        self.assertEqual(len(req), 1)
        self.assertTrue(req.activity_ids)
        self.assert_blocked(job)
        req.action_agri_done()
        self.tr1.action_release()
        job.action_schedule()
        self.assertEqual(job.state, 'planned')

    def test_harvester_followup(self):
        job = self.job(service='combine', machine_id=self.combine.id, implement_id=False)
        job.action_schedule(); job.action_start()
        job.write({'meter_start': 0, 'meter_end': 3, 'meter_recorded': True})
        job.action_complete()
        self.assertEqual(self.combine.engine_hours, 3)
        action = job.action_straw_followup()
        again = job.action_straw_followup()
        self.assertEqual(action['res_id'], again['res_id'])
        followup = self.env['agri.schedule'].browse(action['res_id'])
        self.assertEqual(followup.state, 'queued')
        self.assertEqual(followup.service, 'straw_reaper')
        self.assertEqual(followup.farmer_id, job.farmer_id)

    def booking(self, **values):
        vals = dict(farmer_id=self.farmer.id, village_id=self.v1.id,
                    service_type='seed_drill', area_bigha=12,
                    preferred_datetime=self.start - timedelta(days=1))
        return self.env['dharti.booking'].create({**vals, **values})

    def assign(self, job):
        job.write(dict(machine_id=self.tr1.id, implement_id=self.dr1.id,
                       operator_id=self.op1.id, start_at=self.start,
                       end_at=self.start + timedelta(hours=2)))
        job.action_schedule()

    def test_booking_to_meter_completion(self):
        field = self.env['dharti.field'].create({
            'name': 'East', 'area_bigha': 12, 'farmer_id': self.farmer.id,
            'village_id': self.v1.id,
        })
        booking = self.booking(field_id=field.id, is_group_booking=True, family_count=8)
        booking.action_confirm()
        job = booking.dispatch_id
        booking.action_confirm()
        self.assertEqual(booking.action_open_dispatch()['res_id'], job.id)
        self.assertEqual(job.booking_id, booking)
        self.assertEqual(job.booking_at, booking.booking_timestamp)
        self.assertEqual(job.external_booking_ref, booking.name)
        self.assertEqual(job.village_id, self.v1)
        self.assertEqual(job.farmer_id, self.farmer)
        self.assertEqual(job.field_name, 'East')
        self.assertAlmostEqual(job.acres, 7.5)
        self.assertTrue(job.group_booking)
        self.assertEqual(job.service, 'seed_drill')
        self.assertFalse(job.start_at)
        self.assertEqual(job.preferred_datetime, booking.preferred_datetime)
        booking.preferred_datetime = self.start - timedelta(days=2)
        self.assertEqual(job.preferred_datetime, booking.preferred_datetime)
        with self.assertRaises(UserError):
            booking.action_schedule()
        self.assign(job)
        self.assertEqual(booking.state, 'scheduled')
        self.assertEqual(booking.dispatch_start, job.start_at)
        self.assertIn('01-06-2030', booking._format_hindi_confirmation_message())
        with self.assertRaises(UserError):
            booking.action_start()
        job.action_start()
        self.assertEqual(booking.state, 'in_progress')
        with self.assertRaises(UserError):
            booking.action_cancel()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            job.action_complete()
        self.assertEqual(booking.state, 'in_progress')
        job.write({'meter_start': 0, 'meter_end': 2, 'meter_recorded': True})
        job.action_complete()
        self.assertEqual(booking.state, 'done')
        self.assertEqual(self.tr1.engine_hours, 2)

    def test_delay_reschedule_breakdown_and_cancel(self):
        booking = self.booking(state='confirmed')
        job = booking.dispatch_id
        self.assign(job)
        job.action_rain_delay()
        self.assertEqual(booking.state, 'confirmed')
        self.assertEqual(booking.dispatch_state, 'rain')
        self.assertFalse(booking.dispatch_start)
        self.env['agri.reschedule.wizard'].create({
            'schedule_id': job.id, 'new_start': self.start + timedelta(days=2),
            'duration_hours': 1,
        }).action_apply()
        self.assertEqual(booking.state, 'scheduled')
        self.tr1.action_report_breakdown()
        self.assertEqual(booking.dispatch_state, 'blocked')
        self.assertEqual(booking.state, 'confirmed')
        job.action_cancel()
        self.assertEqual(booking.state, 'cancelled')
        booking.action_reset_inquiry()
        self.assertFalse(booking.dispatch_id)
        booking.action_confirm()
        self.assertNotEqual(booking.dispatch_id, job)
        booking.action_cancel()
        self.assertEqual(booking.dispatch_id.state, 'cancelled')
        self.assertEqual(job.state, 'cancelled')

    def test_service_mapping_and_link_integrity(self):
        for source, expected in [('tractor_rotavator', 'rotavator'), ('combine_harvester', 'combine')]:
            booking = self.booking(service_type=source, state='confirmed')
            job = booking.dispatch_id
            self.assertEqual(job.service, expected)
            with self.assertRaises(UserError):
                job.write({'village_id': self.v2.id})
            with self.assertRaises(UserError):
                booking.write({'service_type': 'small_tools'})
            with self.assertRaises(UserError):
                booking.write({'dispatch_id': False})
            with self.assertRaises(UserError):
                booking.write({'state': 'done'})
        tools = self.booking(service_type='small_tools', state='confirmed')
        self.assertFalse(tools.dispatch_id)

    def test_desk_and_dispatch_access(self):
        desk = new_test_user(self.env, login='deskonly', groups='odoo_temp.group_agri_booking_user')
        manager = new_test_user(self.env, login='dispatchonly', groups='odoo_temp.group_machine_manager')
        booking = self.booking().with_user(desk)
        booking.with_context(default_machine_id=self.tr2.id).action_confirm()
        self.assertEqual(booking.dispatch_state, 'queued')
        with self.assertRaises(AccessError):
            booking.action_open_dispatch()
        job = booking.dispatch_id.with_user(manager)
        self.assertFalse(job.machine_id)
        self.assign(job)
        self.assertEqual(booking.state, 'scheduled')
        booking.action_cancel()
        self.assertEqual(job.state, 'cancelled')

    def test_linked_and_manual_jobs_share_resources(self):
        booking = self.booking(state='confirmed')
        self.job().action_schedule()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.assign(booking.dispatch_id)
        self.assertEqual(booking.state, 'confirmed')
        self.assertEqual(booking.dispatch_state, 'queued')

    def test_parts_and_daily_service_alert(self):
        product = self.env['product.product'].create({'name': 'Test spare', 'is_storable': True})
        self.env['agri.part.rule'].create({
            'equipment_id': self.tr1.id, 'product_id': product.id, 'minimum_qty': 2,
        })
        self.assertTrue(self.tr1.low_parts)
        self.tr1.write({'engine_hours': 250})
        self.env['agri.equipment']._cron_service_due()
        request = self.tr1.request_ids
        self.assertEqual(len(request), 1)
        self.assertTrue(request.agri_low_parts)
        self.assertEqual(request.agri_part_ids.product_id, product)

    def test_booking_company_scope(self):
        other = self.env['res.company'].create({'name': 'Separate fleet'})
        booking = self.booking().with_company(other)
        booking.company_id = other
        booking.action_confirm()
        manager = new_test_user(self.env, login='onecompany', groups='odoo_temp.group_machine_manager')
        for record in (booking, booking.dispatch_id):
            with self.assertRaises(AccessError):
                record.with_user(manager).with_context(allowed_company_ids=[self.env.company.id]).check_access('read')
