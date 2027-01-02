from datetime import timedelta

from lxml import html
from psycopg2.errors import ExclusionViolation

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tests.common import new_test_user
from odoo.tools import mute_logger
from odoo.tools.binary import BinaryBytes


@tagged('post_install', '-at_install')
class TestSchedule(TransactionCase):
    def setUp(self):
        super().setUp()
        self.model = self.env['pashumitra.appointment']
        self.day = fields.Datetime.now().date() + timedelta(days=10)
        self.opening = fields.Datetime.to_datetime(self.day) + timedelta(hours=3, minutes=30)
        self.pet = self.demo('pet_rocky')
        self.staff = self.demo('staff_vet_ananya')
        self.room = self.demo('room_cr1')

    def demo(self, name):
        return self.env.ref('pashumitra_clinic.demo_' + name)

    def book(self, minutes=0, **values):
        visit = self.model.create(dict({
            'appointment_date': self.opening + timedelta(minutes=minutes),
            'staff_id': self.staff.id, 'pet_id': self.pet.id, 'room_id': self.room.id,
        }, **values))
        visit.action_confirm()
        self.env.flush_all()
        return visit

    def test_hours_and_emergency(self):
        self.book(emergency=True)
        self.book(640)
        for offset in (-1, 641):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                self.book(offset)

    @mute_logger('odoo.sql_db')
    def test_conflicts_move_and_cancel(self):
        visit = self.book()
        self.book(20)
        others = dict(staff_id=self.demo('staff_vet_rohan').id,
                      pet_id=self.demo('pet_bruno').id, room_id=self.demo('room_cr2').id)
        for field in others:
            with self.assertRaises(ExclusionViolation), self.env.cr.savepoint():
                self.book(1, **{key: value for key, value in others.items() if key != field})
        with self.assertRaises(ExclusionViolation), self.env.cr.savepoint():
            visit.appointment_date = self.opening + timedelta(minutes=2)
            self.env.flush_all()
        visit.appointment_date = self.opening + timedelta(minutes=40)
        self.book().action_cancel()
        self.book()

    def test_staff_and_bay(self):
        self.staff.write({'leave_start': self.opening, 'leave_end': self.opening + timedelta(minutes=20)})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.book()
        self.book(20)
        for staff, room in [('vet_rohan', 'gb1'), ('groomer_karan', 'cr1'), ('groomer_neha', 'gb1')]:
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                self.book(60, service_type='grooming', staff_id=self.demo('staff_' + staff).id,
                          room_id=self.demo('room_' + room).id)
        slots = self.model._free_slots(self.pet, 'grooming', self.day, self.model)
        self.assertNotIn('09:00', slots)
        self.assertEqual(slots['19:00']['staff_id'], self.demo('staff_groomer_karan').id)
        self.assertNotIn('19:20', slots)

    def test_reminder_once(self):
        tomorrow = (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date() + timedelta(days=1)
        self.opening = fields.Datetime.to_datetime(tomorrow) + timedelta(hours=10)
        visit = self.book()
        self.model._queue_reminders()
        self.assertEqual(visit.reminder_for, visit.appointment_date)
        count = self.env['mail.mail'].search_count([])
        self.model._queue_reminders()
        self.assertEqual(count, self.env['mail.mail'].search_count([]))


@tagged('post_install', '-at_install')
class TestClinicPortal(HttpCase):
    def test_owner_booking(self):
        user = new_test_user(self.env, login='clinic_test', groups='base.group_portal')
        pet = self.env.ref('pashumitra_clinic.demo_pet_rocky')
        pet.owner_id = user.partner_id
        stay = self.env['pashumitra.stay'].create(dict(
            pet_id=pet.id, arrival='2027-02-05', departure='2027-02-06',
            kennel_id=self.env.ref('pashumitra_clinic.dog1').id))
        stay.action_in()
        stay.care_ids.photo = self.env.company.logo
        shot = self.env.ref('pashumitra_clinic.rocky_shot')
        shot.certificate = BinaryBytes(b'cert')
        self.authenticate(user.login, user.login)
        day = (fields.Datetime.now().date() + timedelta(days=14)).isoformat()
        response = self.url_open('/my/clinic', params={'day': day})
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        self.assertIn("Boarding updates", response.text)
        self.assertIn("Health card", response.text)
        self.assertEqual(self.url_open(f"/my/clinic/certificate/{shot.id}").content, b"cert")
        self.assertIn('09:00', page.xpath('//button[@name="slot"]/@value'))
        data = {'csrf_token': page.xpath('//input[@name="csrf_token"]/@value')[0],
                'pet': pet.id, 'day': day, 'slot': '09:00'}
        response = self.url_open('/my/clinic', data=data)
        self.assertEqual(response.status_code, 200)
        visit = self.env['pashumitra.appointment'].search([
            ('pet_id', '=', pet.id), ('appointment_date', '=', day + ' 03:30:00')])
        self.assertEqual(visit.state, 'confirmed')
        response = self.url_open('/my/clinic', data=dict(data, move=visit.id, slot='10:00'))
        self.assertEqual(response.status_code, 200)
        visit.invalidate_recordset()
        self.assertEqual(str(visit.appointment_date), day + ' 04:30:00')
        other = self.env.ref('pashumitra_clinic.demo_pet_bruno')
        self.assertEqual(self.url_open('/my/clinic', data=dict(data, pet=other.id)).status_code, 400)
        outsider = new_test_user(self.env, login='clinic_other_owner', groups='base.group_portal')
        self.authenticate(outsider.login, outsider.login)
        self.assertEqual(self.url_open(f'/my/clinic/certificate/{shot.id}').status_code, 404)
        self.assertEqual(self.url_open('/my/clinic', params={'move': visit.id}).status_code, 404)
        self.assertNotIn('Boarding updates', self.url_open('/my/clinic').text)
