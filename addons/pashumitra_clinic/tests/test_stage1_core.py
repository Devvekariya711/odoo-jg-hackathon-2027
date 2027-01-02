from datetime import datetime, timedelta

from dateutil.relativedelta import relativedelta
from lxml import etree
from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged
from odoo.tools import mute_logger
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestPashumitraStage1Core(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company_main = cls.env.company
        cls.partner_model = cls.env['res.partner']
        cls.pet_model = cls.env['pashumitra.pet']
        cls.staff_model = cls.env['pashumitra.staff']
        cls.room_model = cls.env['pashumitra.room']
        cls.appointment_model = cls.env['pashumitra.appointment']

        cls.india = cls.env.ref('base.in')
        cls.gujarat = cls.env.ref('base.state_in_gj')

        cls.owner = cls.partner_model.create({
            'name': 'Test Family Patel',
            'phone': '+91 98000 11111',
            'email': 'test.patel@pashumitra.example',
            'city': 'Ahmedabad',
            'state_id': cls.gujarat.id,
            'country_id': cls.india.id,
        })
        cls.vet = cls.staff_model.create({
            'name': 'Dr. Test Vet',
            'role': 'vet',
            'is_senior': True,
        })
        cls.groomer = cls.staff_model.create({
            'name': 'Test Groomer',
            'role': 'groomer',
            'is_senior': True,
        })
        cls.room_cr = cls.room_model.create({
            'name': 'Test Consult Room',
            'code': 'TCR-1',
            'room_type': 'consultation',
        })
        cls.room_gb = cls.room_model.create({
            'name': 'Test Grooming Bay',
            'code': 'TGB-1',
            'room_type': 'grooming',
        })

    def test_multi_pet_owner_auto_flag_and_restrict(self):
        self.assertFalse(self.owner.is_pet_owner)
        self.assertEqual(self.owner.pet_count, 0)

        pet_one = self.pet_model.create({
            'name': 'Goldie One',
            'owner_id': self.owner.id,
            'species': 'dog',
            'breed': 'Golden Retriever',
            'weight_kg': 25.0,
        })
        pet_two = self.pet_model.create({
            'name': 'Goldie Two',
            'owner_id': self.owner.id,
            'species': 'dog',
            'breed': 'Golden Retriever',
            'weight_kg': 22.5,
        })

        self.assertTrue(pet_one.code.startswith('PET/'))
        self.assertNotEqual(pet_one.code, pet_two.code)
        self.assertTrue(self.owner.is_pet_owner)
        self.assertEqual(self.owner.pet_count, 2)
        self.assertEqual(set(self.owner.pet_ids.ids), {pet_one.id, pet_two.id})

        action = self.owner.action_view_pets()
        self.assertEqual(action['res_model'], 'pashumitra.pet')
        self.assertEqual(action['domain'], [('owner_id', '=', self.owner.id)])
        self.assertEqual(action['context']['default_owner_id'], self.owner.id)

        # Cannot delete owner while pets are linked (ondelete='restrict')
        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError):
                self.owner.unlink()
                self.env.flush_all()

    def test_pet_profile_age_search_and_attachments(self):
        today = fields.Date.context_today(self.pet_model)
        dob_two_yrs_three_mos = today - relativedelta(years=2, months=3)
        dob_newborn = today - relativedelta(days=10)
        dob_future = today + relativedelta(days=5)

        pet = self.pet_model.create({
            'name': 'Zoro',
            'owner_id': self.owner.id,
            'species': 'dog',
            'breed': 'Labrador Retriever',
            'date_of_birth': dob_two_yrs_three_mos,
            'weight_kg': 28.4,
            'microchip_no': 'MC-TEST-9988',
            'temperament': 'calm',
            'allergies': 'Peanuts',
            'image_1920': (
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
            ),
        })
        newborn = self.pet_model.create({
            'name': 'Tiny',
            'owner_id': self.owner.id,
            'species': 'cat',
            'date_of_birth': dob_newborn,
        })
        unborn = self.pet_model.create({
            'name': 'Future',
            'owner_id': self.owner.id,
            'species': 'other',
            'date_of_birth': dob_future,
        })
        no_dob = self.pet_model.create({
            'name': 'Mystery',
            'owner_id': self.owner.id,
            'species': 'other',
        })

        self.assertEqual(pet.age_display, '2 yrs 3 mos')
        self.assertEqual(newborn.age_display, 'Less than 1 mo')
        self.assertEqual(unborn.age_display, 'Not born yet')
        self.assertFalse(no_dob.age_display)
        self.assertEqual(pet.owner_phone, '+91 98000 11111')
        self.assertTrue(pet.image_128)

        # Fast search via _rec_names_search tuple (name, code, owner_name, owner_phone, microchip_no, breed, allergies)
        for term in ('Zoro', pet.code, 'Test Family', 'Patel', '98000 11111', 'MC-TEST-9988', 'Labrador', 'Peanuts'):
            found_ids = [rec[0] for rec in self.pet_model.name_search(term)]
            self.assertIn(pet.id, found_ids, f'Expected {pet.name} in name_search({term!r})')

        # Direct domain searches and search view omnibox + temperament + icon check
        self.assertIn(pet, self.pet_model.search([('owner_id.name', 'ilike', 'Test Family')]))
        self.assertIn(pet, self.pet_model.search([('allergies', 'ilike', 'Peanut')]))

        search_view = self.pet_model.get_view(view_type='search')
        search_root = etree.fromstring(search_view['arch'])
        omni_nodes = search_root.xpath("//field[@name='name'][@filter_domain]")
        self.assertEqual(len(omni_nodes), 1)
        omni_domain_str = omni_nodes[0].get('filter_domain')
        self.assertIn('allergies', omni_domain_str)
        self.assertIn(pet, self.pet_model.search(safe_eval(omni_domain_str, {'self': 'Peanuts'})))
        self.assertIn(pet, self.pet_model.search(safe_eval(omni_domain_str, {'self': 'Patel'})))
        self.assertTrue(search_root.xpath("//field[@name='temperament']"))

        form_view = self.pet_model.get_view(view_type='form')
        self.assertIn('icon="calendar_today"', form_view['arch'])
        self.assertNotIn('calendar_month', form_view['arch'])

        # Real ir.attachment link & smart button
        self.assertEqual(pet.attachment_count, 0)
        attachment = self.env['ir.attachment'].create({
            'name': 'rabies_cert.txt',
            'raw': b'Vaccination certificate payload',
            'res_model': 'pashumitra.pet',
            'res_id': pet.id,
            'mimetype': 'text/plain',
        })
        pet.invalidate_recordset(['attachment_count'])
        self.assertEqual(pet.attachment_count, 1)

        attach_action = pet.action_view_attachments()
        self.assertEqual(attach_action['res_model'], 'ir.attachment')
        self.assertEqual(attach_action['domain'], [('res_model', '=', 'pashumitra.pet'), ('res_id', '=', pet.id)])
        self.assertEqual(self.env['ir.attachment'].search(attach_action['domain']), attachment)

    def test_constraints_and_partial_microchip_uniqueness(self):
        # Blank/whitespace pet name rejected in Python and SQL
        for bad_name in ('', '   ', False):
            with self.assertRaises(ValidationError):
                self.pet_model.create({'name': bad_name, 'owner_id': self.owner.id})

        # Invalid weight values rejected cleanly in Python create/write
        for bad_weight in (-1.5, 500.01, 1e300, float('nan'), float('inf'), float('-inf')):
            with self.assertRaises(ValidationError):
                self.pet_model.create({
                    'name': 'BadWeight',
                    'owner_id': self.owner.id,
                    'weight_kg': bad_weight,
                })

        # Multiple empty/whitespace/False microchips are allowed
        blank_one = self.pet_model.create({
            'name': '  NoChip1  ',
            'owner_id': self.owner.id,
            'microchip_no': False,
        })
        blank_two = self.pet_model.create({
            'name': 'NoChip2',
            'owner_id': self.owner.id,
            'microchip_no': '   ',
        })
        self.assertEqual(blank_one.name, 'NoChip1')
        self.assertFalse(blank_one.microchip_no)
        self.assertFalse(blank_two.microchip_no)

        with self.assertRaises(ValidationError):
            blank_one.write({'name': '   '})
        with self.assertRaises(ValidationError):
            blank_one.write({'weight_kg': float('nan')})

        # SQL CHECK constraints verified directly
        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError):
                self.cr.execute(
                    'UPDATE pashumitra_pet SET weight_kg = -1.5 WHERE id = %s',
                    (blank_one.id,),
                )
        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError):
                self.cr.execute(
                    "UPDATE pashumitra_pet SET name = '   ' WHERE id = %s",
                    (blank_one.id,),
                )

        # Duplicate / case-variant microchip normalized & rejected by case-insensitive partial UniqueIndex
        chip_one = self.pet_model.create({
            'name': 'ChipOne',
            'owner_id': self.owner.id,
            'microchip_no': ' dup-chip-01 ',
        })
        self.assertEqual(chip_one.microchip_no, 'DUP-CHIP-01')
        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError) as exc_ctx:
                self.pet_model.create({
                    'name': 'ChipTwo',
                    'owner_id': self.owner.id,
                    'microchip_no': 'dup-chip-01',
                })
                self.env.flush_all()
        self.assertIn('microchip', str(exc_ctx.exception).lower())

        # Blank/whitespace room code rejected in Python and SQL; case-variant/spaced normalized & unique
        for bad_code in ('', '   ', False):
            with self.assertRaises(ValidationError):
                self.room_model.create({'name': 'Blank Room', 'code': bad_code})
        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError):
                self.cr.execute(
                    "UPDATE pashumitra_room SET code = '  ' WHERE id = %s",
                    (self.room_cr.id,),
                )
        for dup_code in ('TCR-1', 'tcr-1', ' tcr-1 '):
            with mute_logger('odoo.sql_db'), self.cr.savepoint():
                with self.assertRaises(IntegrityError):
                    self.room_model.create({
                        'name': 'Duplicate Room',
                        'code': dup_code,
                        'room_type': 'consultation',
                    })
                    self.env.flush_all()

        # Appointment duration validation (int, non-bool, 1..1440) and date overflow guard
        pet = blank_one
        for bad_duration in (0, -10, 1441, True, False, None, 0.5, 20.9, 'abc'):
            with self.assertRaises(ValidationError):
                self.appointment_model.create({
                    'pet_id': pet.id,
                    'appointment_date': '2027-01-10 05:00:00',
                    'duration_minutes': bad_duration,
                })
        with self.assertRaises(ValidationError):
            self.appointment_model.create({
                'pet_id': False,
                'appointment_date': '2027-01-10 05:00:00',
            })
        with self.assertRaises(ValidationError):
            self.appointment_model.create({
                'pet_id': pet.id,
                'appointment_date': '9999-12-31 23:55:00',
                'duration_minutes': 20,
            })

        valid_apt = self.appointment_model.create({
            'pet_id': pet.id,
            'appointment_date': '2027-01-10 05:00:00',
        })
        for bad_duration in (0, 1441, True, 0.5, 'abc'):
            with self.assertRaises(ValidationError):
                valid_apt.write({'duration_minutes': bad_duration})
        with self.assertRaises(ValidationError):
            valid_apt.write({'appointment_date': '9999-12-31 23:55:00'})

        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError):
                self.cr.execute(
                    'UPDATE pashumitra_appointment SET duration_minutes = 0 WHERE id = %s',
                    (valid_apt.id,),
                )

    def test_appointment_defaults_persistence_and_workflow(self):
        pet = self.pet_model.create({
            'name': 'Buddy',
            'owner_id': self.owner.id,
            'species': 'dog',
        })
        start_dt = datetime(2027, 1, 15, 4, 30, 0)

        consult = self.appointment_model.create({
            'pet_id': pet.id,
            'service_type': 'consultation',
            'staff_id': self.vet.id,
            'room_id': self.room_cr.id,
            'appointment_date': start_dt,
            'reason': 'Annual check',
        })
        groom = self.appointment_model.create({
            'pet_id': pet.id,
            'service_type': 'grooming',
            'staff_id': self.groomer.id,
            'room_id': self.room_gb.id,
            'appointment_date': start_dt,
        })

        self.assertTrue(consult.name.startswith('APT/'))
        self.assertEqual(consult.duration_minutes, 20)
        self.assertEqual(consult.end_datetime, start_dt + timedelta(minutes=20))
        self.assertEqual(consult.owner_id, self.owner)
        self.assertEqual(consult.owner_phone, self.owner.phone)

        self.assertEqual(groom.duration_minutes, 60)
        self.assertEqual(groom.end_datetime, start_dt + timedelta(minutes=60))
        self.assertEqual(pet.appointment_count, 2)

        # default_get respects default_service_type while honoring explicit default_duration_minutes
        groom_defaults = self.appointment_model.with_context(
            default_service_type='grooming'
        ).default_get(['service_type', 'duration_minutes'])
        self.assertEqual(groom_defaults['duration_minutes'], 60)
        custom_defaults = self.appointment_model.with_context(
            default_service_type='grooming',
            default_duration_minutes=45,
        ).default_get(['service_type', 'duration_minutes'])
        self.assertEqual(custom_defaults['duration_minutes'], 45)

        # write({'service_type': ...}) updates duration when omitted (and preserves custom on unchanged service)
        consult.write({'service_type': 'grooming'})
        self.assertEqual(consult.duration_minutes, 60)
        self.assertEqual(consult.end_datetime, start_dt + timedelta(minutes=60))
        groom.write({'duration_minutes': 90})
        (consult | groom).write({'service_type': 'grooming'})
        self.assertEqual(consult.duration_minutes, 60)
        self.assertEqual(groom.duration_minutes, 90)
        consult.write({'service_type': 'consultation'})
        self.assertEqual(consult.duration_minutes, 20)
        groom.write({'service_type': 'grooming', 'duration_minutes': 60})

        # Manual owner_id desync rejected, while pet.owner_id reassignment still syncs stored apt.owner_id
        other_owner = self.partner_model.create({'name': 'Reassigned Owner', 'phone': '+91 90000 11111'})
        with self.assertRaises(ValidationError):
            consult.write({'owner_id': other_owner.id})
        with self.assertRaises(ValidationError):
            self.appointment_model.create({
                'pet_id': pet.id,
                'owner_id': other_owner.id,
                'appointment_date': start_dt,
            })
        pet.write({'owner_id': other_owner.id})
        self.assertEqual(consult.owner_id, other_owner)
        self.assertEqual(consult.owner_phone, '+91 90000 11111')
        pet.write({'owner_id': self.owner.id})

        # Invalid direct button transitions and ORM state bypass blocked
        with self.assertRaises(UserError):
            consult.action_done()
        with self.assertRaises(UserError):
            consult.action_reset_draft()
        with self.assertRaises(UserError):
            consult.write({'state': 'done'})

        # Same-state no-op is allowed
        consult.write({'state': 'draft'})
        self.assertEqual(consult.state, 'draft')

        # draft -> confirmed -> done
        consult.action_confirm()
        self.assertEqual(consult.state, 'confirmed')
        with self.assertRaises(UserError):
            consult.action_confirm()

        consult.action_done()
        self.assertEqual(consult.state, 'done')
        with self.assertRaises(UserError):
            consult.action_cancel()
        with self.assertRaises(UserError):
            consult.write({'state': 'draft'})
        with self.assertRaises(UserError):
            consult.write({'state': 'cancelled'})
        for field_vals in (
            {'pet_id': pet.id},
            {'service_type': 'grooming'},
            {'staff_id': self.groomer.id},
            {'room_id': self.room_gb.id},
            {'appointment_date': start_dt + timedelta(days=1)},
            {'duration_minutes': 45},
            {'company_id': self.company_main.id},
            {'reason': 'Tamper'},
            {'name': 'APT/HACK'},
        ):
            with self.assertRaises(UserError):
                consult.write(field_vals)
        # Post-visit notes remain editable on done appointments
        consult.write({'notes': 'Follow-up call scheduled'})
        self.assertEqual(consult.notes, 'Follow-up call scheduled')

        # draft -> cancelled -> draft -> confirmed -> cancelled
        groom.action_cancel()
        self.assertEqual(groom.state, 'cancelled')
        with self.assertRaises(UserError):
            groom.action_cancel()
        with self.assertRaises(UserError):
            groom.write({'state': 'confirmed'})

        groom.action_reset_draft()
        self.assertEqual(groom.state, 'draft')
        groom.appointment_date = consult.end_datetime
        groom.action_confirm()
        groom.action_cancel()
        self.assertEqual(groom.state, 'cancelled')

    def test_form_view_smoke_checks(self):
        # Owner form smoke check
        with Form(self.partner_model.with_context(default_is_pet_owner=True)) as owner_form:
            owner_form.name = 'Form Owner'
            owner_form.phone = '+91 98111 22222'
            owner_form.owner_stage = 'enquiry'
            form_owner = owner_form.save()
        self.assertTrue(form_owner.is_pet_owner)

        # Pet form smoke check
        with Form(self.pet_model) as pet_form:
            pet_form.name = 'Form Pet'
            pet_form.owner_id = form_owner
            pet_form.species = 'dog'
            pet_form.breed = 'Beagle'
            pet_form.weight_kg = 11.2
            pet_form.temperament = 'anxious'
            form_pet = pet_form.save()
        self.assertEqual(form_pet.owner_phone, '+91 98111 22222')
        book_action = form_pet.action_book_appointment()
        self.assertEqual(book_action['context']['default_pet_id'], form_pet.id)
        self.assertEqual(book_action['context']['default_company_id'], form_pet.company_id.id)
        view_apts_action = form_pet.action_view_appointments()
        self.assertEqual(view_apts_action['context']['default_company_id'], form_pet.company_id.id)

        # Appointment form onchange + save smoke check
        with Form(self.appointment_model.with_context(default_pet_id=form_pet.id)) as apt_form:
            apt_form.appointment_date = '2027-01-20 06:00:00'
            self.assertEqual(apt_form.duration_minutes, 20)
            apt_form.service_type = 'grooming'
            self.assertEqual(apt_form.duration_minutes, 60)
            apt_form.service_type = 'consultation'
            self.assertEqual(apt_form.duration_minutes, 20)
            apt_form.staff_id = self.vet
            apt_form.room_id = self.room_cr
            form_apt = apt_form.save()
        form_apt.action_confirm()
        self.assertEqual(form_apt.state, 'confirmed')

    def test_non_admin_user_access_and_multicompany(self):
        # Plain base.group_user must be able to open standard Contacts list & form without AccessError
        plain_user = self.env['res.users'].create({
            'name': 'Plain Employee',
            'login': 'plain_stage1_test',
            'email': 'plain@pashumitra.example',
            'company_id': self.company_main.id,
            'company_ids': [Command.set([self.company_main.id])],
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        p_env = self.env(user=plain_user)
        plain_list_arch = p_env['res.partner'].get_view(view_type='list')['arch']
        plain_form_arch = p_env['res.partner'].get_view(view_type='form')['arch']
        plain_search_arch = p_env['res.partner'].get_view(view_type='search')['arch']
        for restricted_name in ('pet_count', 'pet_ids', 'is_pet_owner', 'owner_stage'):
            self.assertNotIn(f'name="{restricted_name}"', plain_list_arch)
            self.assertNotIn(f'name="{restricted_name}"', plain_form_arch)
        self.assertNotIn('filter_pet_owner', plain_search_arch)
        self.assertTrue(p_env['res.partner'].web_search_read([('id', '=', self.owner.id)], {'name': {}, 'phone': {}})['records'])
        with Form(p_env['res.partner'].browse(self.owner.id)) as partner_form:
            self.assertEqual(partner_form.name, 'Test Family Patel')
        with self.assertRaises(AccessError):
            p_env['pashumitra.pet'].search([])

        reception_user = self.env['res.users'].create({
            'name': 'Clinic Receptionist',
            'login': 'reception_stage1_test',
            'email': 'reception@pashumitra.example',
            'company_id': self.company_main.id,
            'company_ids': [Command.set([self.company_main.id])],
            'group_ids': [Command.set([self.env.ref('pashumitra_clinic.group_pashumitra_user').id])],
        })
        vet_user = self.env['res.users'].create({
            'name': 'Clinic Vet User',
            'login': 'vet_stage1_test',
            'email': 'vet@pashumitra.example',
            'company_id': self.company_main.id,
            'company_ids': [Command.set([self.company_main.id])],
            'group_ids': [Command.set([self.env.ref('pashumitra_clinic.group_pashumitra_vet').id])],
        })
        manager_user = self.env['res.users'].create({
            'name': 'Clinic Manager User',
            'login': 'manager_stage1_test',
            'email': 'manager@pashumitra.example',
            'company_id': self.company_main.id,
            'company_ids': [Command.set([self.company_main.id])],
            'group_ids': [Command.set([self.env.ref('pashumitra_clinic.group_pashumitra_manager').id])],
        })

        u_env = self.env(user=reception_user)
        v_env = self.env(user=vet_user)
        m_env = self.env(user=manager_user)

        # Allowed: create new partner without is_pet_owner then link via pet create (_flag_owners)
        owner = u_env['res.partner'].create({
            'name': 'Reception Created Owner',
            'phone': '+91 98765 00001',
        })
        self.assertFalse(owner.is_pet_owner)
        pet = u_env['pashumitra.pet'].create({
            'name': 'Reception Pet',
            'owner_id': owner.id,
            'species': 'dog',
        })
        self.assertTrue(owner.is_pet_owner)
        owner.write({'owner_stage': 'active'})

        # Least-privilege: reception cannot edit/archive company partner or internal user partner (or attach to them)
        admin_partner = self.env.ref('base.user_admin').partner_id
        with self.assertRaises(AccessError):
            u_env['res.partner'].browse(self.company_main.partner_id.id).write({'active': False})
        # base/models/res_partner.py checks active-user archival before ORM write ACL
        with self.assertRaises((AccessError, ValidationError)):
            u_env['res.partner'].browse(admin_partner.id).write({'active': False})
        for protected_partner in (self.company_main.partner_id, admin_partner):
            with self.assertRaises(AccessError):
                u_env['res.partner'].browse(protected_partner.id).write({'phone': '+91 00000 00000'})
            with self.assertRaises(AccessError):
                u_env['ir.attachment'].create({
                    'name': 'forbidden.txt',
                    'raw': b'nope',
                    'res_model': 'res.partner',
                    'res_id': protected_partner.id,
                })

        cert = u_env['ir.attachment'].create({
            'name': 'vax_card.txt',
            'raw': b'cert-data',
            'res_model': 'pashumitra.pet',
            'res_id': pet.id,
        })
        self.assertEqual(cert.res_id, pet.id)

        # Non-su cannot create directly in done state or tamper with sequence code/reference
        with self.assertRaises(UserError):
            u_env['pashumitra.appointment'].create({
                'pet_id': pet.id,
                'appointment_date': '2027-01-12 04:00:00',
                'state': 'done',
            })
        with self.assertRaises(UserError):
            pet.write({'code': 'PET/FORGED'})
        with self.assertRaises(ValidationError):
            u_env['pashumitra.appointment'].create({
                'pet_id': pet.id,
                'owner_id': owner.id,
                'appointment_date': '2027-01-12 04:30:00',
            })

        apt = u_env['pashumitra.appointment'].create({
            'pet_id': pet.id,
            'service_type': 'consultation',
            'staff_id': self.vet.id,
            'room_id': self.room_cr.id,
            'appointment_date': '2027-01-12 05:00:00',
        })
        with self.assertRaises(UserError):
            apt.write({'name': 'APT/FORGED'})
        apt.action_confirm()
        self.assertEqual(apt.state, 'confirmed')
        # Can read staff and rooms
        self.assertIn(self.vet.id, u_env['pashumitra.staff'].search([]).ids)
        self.assertIn(self.room_cr.id, u_env['pashumitra.room'].search([]).ids)

        # Restricted: cannot delete partner, pet, or appointment; cannot modify staff/rooms
        with self.assertRaises(AccessError):
            owner.unlink()
        with self.assertRaises(AccessError):
            pet.unlink()
        with self.assertRaises(AccessError):
            apt.unlink()
        with self.assertRaises(AccessError):
            u_env['pashumitra.staff'].create({'name': 'Unauthorized Vet', 'role': 'vet'})
        with self.assertRaises(AccessError):
            u_env['pashumitra.room'].create({'name': 'Unauthorized Room', 'code': 'UN-1'})

        # Vet has cru on pets/appointments and read-only on staff/rooms
        v_pet = v_env['pashumitra.pet'].browse(pet.id)
        v_pet.write({'medical_notes': 'Healthy coat'})
        self.assertEqual(v_pet.medical_notes, 'Healthy coat')
        with self.assertRaises(AccessError):
            v_pet.unlink()
        with self.assertRaises(AccessError):
            v_env['pashumitra.staff'].create({'name': 'Vet Staff Try', 'role': 'assistant'})

        # Manager has full CRUD on staff/rooms/pets/appointments; pet.unlink() restricted by linked appointment
        mgr_room = m_env['pashumitra.room'].create({'name': 'Manager Room', 'code': 'mr-1'})
        self.assertEqual(mgr_room.code, 'MR-1')
        mgr_room.unlink()
        with mute_logger('odoo.sql_db'), self.cr.savepoint():
            with self.assertRaises(IntegrityError):
                m_env['pashumitra.pet'].browse(pet.id).unlink()
                self.env.flush_all()

        # Multi-company isolation, transfer blocking, and cross-company PII exfiltration prevention
        other_company = self.env['res.company'].create({'name': 'Other Vet Branch'})
        other_owner = self.partner_model.create({
            'name': 'Other Branch Owner',
            'phone': '+91 77777 55555',
            'company_id': other_company.id,
        })
        other_pet = self.pet_model.create({
            'name': 'Other Branch Pet',
            'owner_id': other_owner.id,
            'company_id': other_company.id,
        })
        other_room = self.room_model.create({
            'name': 'Other Room',
            'code': 'tcr-1',
            'company_id': other_company.id,
        })
        self.assertEqual(other_room.code, 'TCR-1')
        other_staff = self.staff_model.create({
            'name': 'Other Vet',
            'role': 'vet',
            'company_id': other_company.id,
        })
        other_apt = self.appointment_model.create({
            'pet_id': other_pet.id,
            'company_id': other_company.id,
            'appointment_date': '2027-01-12 06:00:00',
        })
        mgr_b = self.env['res.users'].create({
            'name': 'Branch B Manager',
            'login': 'mgr_b_stage1_test',
            'email': 'mgr.b@pashumitra.example',
            'company_id': other_company.id,
            'company_ids': [Command.set([other_company.id])],
            'group_ids': [Command.set([self.env.ref('pashumitra_clinic.group_pashumitra_manager').id])],
        })
        b_env = self.env(user=mgr_b)

        self.assertNotIn(other_pet.id, u_env['pashumitra.pet'].search([]).ids)
        self.assertNotIn(other_room.id, u_env['pashumitra.room'].search([]).ids)
        self.assertNotIn(other_staff.id, u_env['pashumitra.staff'].search([]).ids)
        self.assertNotIn(other_apt.id, u_env['pashumitra.appointment'].search([]).ids)

        # Cannot move records across companies via write({'company_id': ...})
        with self.assertRaises(AccessError):
            pet.write({'company_id': other_company.id})
        with self.assertRaises(AccessError):
            apt.write({'company_id': other_company.id})
        with self.assertRaises(AccessError):
            b_env['pashumitra.pet'].browse(other_pet.id).write({'company_id': self.company_main.id})

        # Cannot link foreign records (blocks cross-company PII leak for both reception and Branch B manager)
        with self.assertRaises(AccessError):
            u_env['pashumitra.appointment'].create({
                'pet_id': other_pet.id,
                'company_id': self.company_main.id,
                'appointment_date': '2027-01-12 07:00:00',
            })
        with self.assertRaises(AccessError):
            u_env['pashumitra.appointment'].create({
                'pet_id': pet.id,
                'staff_id': other_staff.id,
                'room_id': other_room.id,
                'appointment_date': '2027-01-12 07:00:00',
            })
        with self.assertRaises(AccessError):
            b_env['pashumitra.appointment'].create({
                'pet_id': pet.id,
                'company_id': other_company.id,
                'appointment_date': '2027-01-12 07:00:00',
            })
        strict_owner_a = self.partner_model.create({
            'name': 'Strict Company A Owner',
            'phone': '+91 91111 22222',
            'company_id': self.company_main.id,
        })
        with self.assertRaises(AccessError):
            b_env['pashumitra.pet'].create({
                'name': 'Cross Owner Pet',
                'owner_id': strict_owner_a.id,
                'company_id': other_company.id,
            })
        # Also verify shared partner (company_id=False) stays allowed on pet creation
        shared_owner = self.partner_model.create({
            'name': 'Shared Contact',
            'company_id': False,
        })
        shared_pet = self.pet_model.create({
            'name': 'Shared Pet',
            'owner_id': shared_owner.id,
            'company_id': self.company_main.id,
        })
        self.assertEqual(shared_pet.owner_id, shared_owner)
        # Even su/admin cannot link mismatched company records (_check_company_auto=True)
        with self.assertRaises(UserError):
            self.appointment_model.create({
                'pet_id': other_pet.id,
                'company_id': self.company_main.id,
                'appointment_date': '2027-01-12 08:00:00',
            })
        with self.assertRaises(UserError):
            self.pet_model.create({
                'name': 'Mismatch Pet',
                'owner_id': other_owner.id,
                'company_id': self.company_main.id,
            })

    def test_demo_data_loaded(self):
        patel_family = self.env.ref('pashumitra_clinic.demo_owner_patel_family', raise_if_not_found=False)
        if not patel_family:
            self.skipTest('Demo data not loaded in this database.')

        vets = self.staff_model.search([('role', '=', 'vet')])
        groomers = self.staff_model.search([('role', '=', 'groomer')])
        senior_groomers = groomers.filtered('is_senior')
        consult_rooms = self.room_model.search([('room_type', '=', 'consultation')])
        groom_bays = self.room_model.search([('room_type', '=', 'grooming')])

        self.assertGreaterEqual(len(vets), 3)
        self.assertGreaterEqual(len(groomers), 4)
        self.assertGreaterEqual(len(senior_groomers), 1)
        self.assertGreaterEqual(len(consult_rooms.filtered(lambda r: r.code in ('CR-1', 'CR-2'))), 2)
        self.assertGreaterEqual(len(groom_bays.filtered(lambda r: r.code == 'GB-1')), 1)

        self.assertEqual(patel_family.country_id, self.india)
        self.assertEqual(patel_family.state_id, self.gujarat)
        self.assertGreaterEqual(patel_family.pet_count, 2)
        self.assertTrue(all(p.breed == 'Golden Retriever' for p in patel_family.pet_ids))

        bruno = self.env.ref('pashumitra_clinic.demo_pet_bruno')
        milo = self.env.ref('pashumitra_clinic.demo_pet_milo')
        rocky = self.env.ref('pashumitra_clinic.demo_pet_rocky')
        self.assertEqual(milo.breed, 'Indie Puppy')
        self.assertEqual(rocky.temperament, 'reactive')
        self.assertIn(bruno.id, [rec[0] for rec in self.pet_model.name_search('Meera')])
        self.assertIn(bruno.id, [rec[0] for rec in self.pet_model.name_search('Patel')])
        self.assertIn(bruno.id, [rec[0] for rec in self.pet_model.name_search('Chicken')])
        self.assertIn(rocky.id, [rec[0] for rec in self.pet_model.name_search('Penicillin')])
        self.assertGreaterEqual(
            self.appointment_model.search_count([('id', 'in', [
                self.env.ref('pashumitra_clinic.demo_appointment_bruno_grooming').id,
                self.env.ref('pashumitra_clinic.demo_appointment_milo_vaccine').id,
                self.env.ref('pashumitra_clinic.demo_appointment_rocky_checkup').id,
            ])]),
            3,
        )
