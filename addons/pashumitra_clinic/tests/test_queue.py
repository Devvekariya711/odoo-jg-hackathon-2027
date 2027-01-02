from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestQueue(TransactionCase):
    def test_cron_queue(self):
        def ref(name):
            return self.env.ref('pashumitra_clinic.' + name)

        today = (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date()
        pet = ref('demo_pet_rocky')
        pet.owner_id.email = 'clinic-queue@example.invalid'
        start = fields.Datetime.to_datetime(today) + timedelta(days=1, hours=8)
        visit = self.env['pashumitra.appointment'].create({
            'pet_id': pet.id, 'appointment_date': start, 'staff_id': ref('demo_staff_vet_ananya').id,
            'room_id': ref('demo_room_cr1').id})
        visit.action_confirm()
        shot = self.env['pashumitra.vaccine'].create({
            'name': 'Test booster', 'pet_id': pet.id, 'given': today,
            'due_date': today + timedelta(days=7)})
        for name, period in [('clinic_reminders', 'hours'), ('booster_cron', 'days')]:
            job = ref(name)
            self.assertEqual((job.active, job.interval_number, job.interval_type), (True, 1, period))
            self.assertTrue(job.nextcall)
            # Direct cron triggers use a separate transaction. Execute the registered
            # action here so it can see this test’s uncommitted fixtures.
            job.ir_actions_server_id.with_user(job.user_id).run()
        self.env.invalidate_all()
        messages = visit.reminder_mail_id | shot.reminder_mail_id
        self.assertEqual(len(messages), 2)
        self.assertIn('13:30 IST', visit.reminder_mail_id.body_html)
        self.assertTrue(all(m.state == 'outgoing' and m.email_to == pet.owner_id.email for m in messages))
        visit._queue_reminders()
        shot._notify_due()
        self.assertEqual(messages, visit.reminder_mail_id | shot.reminder_mail_id)
        visit.appointment_date = start + timedelta(minutes=20)
        shot.completed = True
        self.assertTrue(all(m.state == 'cancel' for m in messages))
        visit._queue_reminders()
        self.assertIn('13:50 IST', visit.reminder_mail_id.body_html)
        replacement = visit.reminder_mail_id
        visit.action_cancel()
        self.assertEqual(replacement.state, 'cancel')
