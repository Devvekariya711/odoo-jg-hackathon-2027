from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestMedical(TransactionCase):
    def test_history(self):
        visit = self.env.ref('pashumitra_clinic.rocky_visit')
        self.assertIn(visit, visit.pet_id.visit_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            visit.vet_id = self.env.ref('pashumitra_clinic.demo_staff_groomer_karan')
        staff = new_test_user(self.env, login='desk_test', groups='pashumitra_clinic.group_pashumitra_user')
        with self.assertRaises(AccessError):
            visit.with_user(staff).read(['diagnosis'])
        shot = self.env.ref('pashumitra_clinic.rocky_shot')
        self.assertTrue(shot.with_user(staff).read(['due_date']))
        shot.due_date = fields.Date.today() + timedelta(days=3)
        shot._notify_due()
        self.assertEqual(shot.alerted_for, shot.due_date)
        count = self.env['mail.mail'].search_count([])
        shot._notify_due()
        self.assertEqual(count, self.env['mail.mail'].search_count([]))
