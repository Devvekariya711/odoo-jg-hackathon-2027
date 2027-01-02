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

    def test_front_desk_limits(self):
        user = new_test_user(self.env, login='reception_scope', groups='pashumitra_clinic.group_pashumitra_user')
        for model in ('pashumitra.dashboard', 'pashumitra.benefit', 'pashumitra.visit'):
            with self.assertRaises(AccessError):
                self.env[model].with_user(user).check_access('read')
        with self.assertRaises(AccessError):
            self.env.ref('pashumitra_clinic.rocky_shot').with_user(user).write({'completed': True})

    def test_clinic_fields_by_role(self):
        def form(model, user, xml_id):
            return self.env[model].with_user(user).get_view(self.env.ref(xml_id).id, 'form')['arch']

        admin = self.env.ref('base.user_admin')
        staff = new_test_user(self.env, login='desk_form', groups='pashumitra_clinic.group_pashumitra_user')
        pet_view = 'pashumitra_clinic.view_pashumitra_pet_form'
        self.assertIn('name="visit_ids"', form('pashumitra.pet', admin, pet_view))
        self.assertNotIn('name="visit_ids"', form('pashumitra.pet', staff, pet_view))
        bill = form('account.move', admin, 'account.view_move_form')
        self.assertIn('name="clinic_pet_id"', bill)
        self.assertIn('name="clinic_service"', bill)
        self.assertIn('name="clinic_channel"', form(
            'account.payment.register', admin, 'account.view_account_payment_register_form'))
        self.assertIn('name="clinic_channel"', form('account.payment', admin, 'account.view_account_payment_form'))
