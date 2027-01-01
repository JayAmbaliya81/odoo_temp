from datetime import datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAgriBooking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.district_indore = cls.env.ref('odoo_temp.district_indore')
        cls.district_ujjain = cls.env.ref('odoo_temp.district_ujjain')
        cls.village_kampel = cls.env.ref('odoo_temp.village_07_kampel')
        cls.village_sanwer = cls.env.ref('odoo_temp.village_04_sanwer')

        cls.village_ujjain_sample = cls.env['dharti.village'].create({
            'name': 'Badnagar',
            'district_id': cls.district_ujjain.id,
            'tehsil': 'Badnagar',
        })

        cls.farmer_ram = cls.env['res.partner'].create({
            'name': 'Ramesh Patidar',
            'phone': '+91 98260 11223',
            'is_farmer': True,
            'village_id': cls.village_kampel.id,
        })

        cls.sarpanch_mohan = cls.env['res.partner'].create({
            'name': 'Mohan Singh Sarpanch',
            'phone': '+91 98260 99887',
            'is_farmer': True,
            'is_sarpanch': True,
            'village_id': cls.village_kampel.id,
        })

        cls.field_ram_east = cls.env['dharti.field'].create({
            'name': 'Nadi Wala Khet',
            'farmer_id': cls.farmer_ram.id,
            'area_bigha': 12.0,
            'usual_crop': 'soybean',
            'soil_type': 'black',
        })

        cls.group_rate_seed_drill = cls.env.ref('odoo_temp.group_rate_seed_drill_cluster')

    def test_01_indore_40_villages_seeded(self):
        indore_villages = self.env['dharti.village'].search([
            ('district_id', '=', self.district_indore.id),
        ])
        self.assertGreaterEqual(len(indore_villages), 40)
        self.assertAlmostEqual(self.district_indore.bigha_to_acre, 0.625, places=3)

    def test_02_district_bigha_to_acre_conversion(self):
        # Indore: 12 bigha * 0.625 = 7.50 acres
        self.assertEqual(self.field_ram_east.village_id, self.village_kampel)
        self.assertAlmostEqual(self.field_ram_east.area_acres, 7.50, places=2)

        # Ujjain: 12 bigha * 0.500 = 6.00 acres
        ujjain_field = self.env['dharti.field'].create({
            'name': 'Highway Khet',
            'farmer_id': self.farmer_ram.id,
            'village_id': self.village_ujjain_sample.id,
            'area_bigha': 12.0,
            'usual_crop': 'wheat',
        })
        self.assertAlmostEqual(ujjain_field.area_acres, 6.00, places=2)

        with self.assertRaises(ValidationError):
            self.env['dharti.field'].create({
                'name': 'Invalid Zero Field',
                'farmer_id': self.farmer_ram.id,
                'village_id': self.village_kampel.id,
                'area_bigha': 0.0,
                'usual_crop': 'wheat',
            })

    def test_03_returning_farmer_saved_field_autofill(self):
        # Using Form simulates picking saved field from dropdown without re-entering measurements
        booking_form = Form(self.env['dharti.booking'])
        booking_form.farmer_id = self.farmer_ram
        booking_form.field_id = self.field_ram_east
        booking_form.request_source = 'whatsapp_voice'
        booking_form.service_type = 'tractor_rotavator'
        booking_form.preferred_datetime = datetime(2027, 6, 15, 6, 0, 0)
        booking = booking_form.save()

        self.assertNotEqual(booking.name, 'New')
        self.assertEqual(booking.village_id, self.village_kampel)
        self.assertAlmostEqual(booking.area_bigha, 12.0, places=2)
        self.assertAlmostEqual(booking.area_acres, 7.50, places=2)
        self.assertEqual(booking.crop, 'soybean')
        self.assertEqual(booking.standard_rate, 1000.0)
        self.assertEqual(booking.agreed_rate, 1000.0)

    def test_04_booking_workflow_statuses(self):
        booking = self.env['dharti.booking'].create({
            'farmer_id': self.farmer_ram.id,
            'field_id': self.field_ram_east.id,
            'request_source': 'missed_call',
            'service_type': 'small_tools',
            'preferred_datetime': datetime(2027, 6, 20, 8, 30, 0),
        })
        self.assertEqual(booking.state, 'inquiry')
        booking.action_confirm()
        self.assertEqual(booking.state, 'confirmed')
        booking.action_schedule()
        self.assertEqual(booking.state, 'scheduled')
        booking.action_start()
        self.assertEqual(booking.state, 'in_progress')
        booking.action_done()
        self.assertEqual(booking.state, 'done')

        with self.assertRaises(UserError):
            booking.action_cancel()

        # Cancel & reset flow
        booking_cancel = self.env['dharti.booking'].create({
            'farmer_id': self.farmer_ram.id,
            'village_id': self.village_sanwer.id,
            'request_source': 'phone_call',
            'service_type': 'small_tools',
            'preferred_datetime': datetime(2027, 8, 10, 9, 0, 0),
        })
        booking_cancel.action_cancel()
        self.assertEqual(booking_cancel.state, 'cancelled')
        with self.assertRaises(UserError):
            booking_cancel.action_confirm()
        booking_cancel.action_reset_inquiry()
        self.assertEqual(booking_cancel.state, 'inquiry')

    def test_05_group_booking_and_agreed_rate(self):
        booking = self.env['dharti.booking'].create({
            'farmer_id': self.sarpanch_mohan.id,
            'village_id': self.village_kampel.id,
            'request_source': 'phone_call',
            'service_type': 'seed_drill',
            'crop': 'soybean',
            'area_bigha': 80.0,
            'preferred_datetime': datetime(2027, 6, 18, 7, 0, 0),
            'is_group_booking': True,
            'group_name': 'Kampel 20-Family Sowing Group',
            'group_organizer_id': self.sarpanch_mohan.id,
            'family_count': 20,
            'apply_group_rate': True,
            'group_rate_id': self.group_rate_seed_drill.id,
        })
        self.assertEqual(booking.standard_rate, 900.0)
        self.assertEqual(booking.agreed_rate, 800.0)
        self.assertAlmostEqual(booking.area_acres, 50.0, places=2)

    def test_06_hindi_confirmation_and_call_note_chatter(self):
        booking = self.env['dharti.booking'].create({
            'farmer_id': self.farmer_ram.id,
            'field_id': self.field_ram_east.id,
            'request_source': 'whatsapp_voice',
            'service_type': 'combine_harvester',
            'crop': 'wheat',
            'preferred_datetime': datetime(2027, 3, 25, 9, 30, 0),
        })
        initial_msg_count = len(booking.message_ids)

        booking.action_send_hindi_confirmation()
        self.assertTrue(booking.confirmation_sent)
        self.assertTrue(booking.confirmation_sent_at)
        self.assertIn(booking.name, booking.last_hindi_message)
        self.assertIn('कंबाइन हार्वेस्टर', booking.last_hindi_message)
        self.assertIn('Nadi Wala Khet', booking.last_hindi_message)
        self.assertGreater(len(booking.message_ids), initial_msg_count)

        # Follow-up call note wizard logs to Chatter
        wizard = self.env['agri.call.note.wizard'].create({
            'booking_id': booking.id,
            'call_outcome': 'connected',
            'note': 'Farmer confirmed gate access near canal bridge at 9:30 AM.',
        })
        msg_before_note = len(booking.message_ids)
        wizard.action_log_note()
        self.assertGreater(len(booking.message_ids), msg_before_note)
        self.assertIn('canal bridge', booking.message_ids[0].body)
