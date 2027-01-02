"""Run inside clinic_final with outbound mail disabled. Use committed synthetic fixtures."""
from datetime import timedelta
from odoo import fields

assert env.cr.dbname == 'clinic_final'
assert not env['ir.mail_server'].search_count([]) and not env.ref('mail.ir_cron_mail_scheduler_action').active
company = env['res.company'].search([('name', '=', 'PashuMitra Ahmedabad Demo')])
demo = env(context=dict(env.context, allowed_company_ids=[company.id], tracking_disable=True,
                        mail_notify_force_send=False, tz='Asia/Kolkata'))
today = (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date()
address = 'patel.household@example.invalid'
owner = demo['res.partner'].search([('email', '=', address), ('company_id', '=', company.id)])
if not owner:
    owner = demo['res.partner'].create(dict(name='Kavya Patel', email=address, company_id=company.id,
        country_id=company.country_id.id, state_id=company.state_id.id, city='Ahmedabad',
        owner_stage='enquiry', lead_source='call'))
    pet = demo['pashumitra.pet'].create(dict(name='Chiku', breed='Indie', species='dog', owner_id=owner.id,
        weight_kg=7.2, temperament='anxious', allergies='Sensitive to wheat', feeding_notes='Rice and pumpkin'))
    vet = demo['pashumitra.staff'].create(dict(name='Dr Mira Shah', role='vet', is_senior=True))
    room = demo['pashumitra.room'].create(dict(name='Consultation 1', room_type='consultation', code='C1'))
    visit = demo['pashumitra.appointment'].create(dict(pet_id=pet.id, staff_id=vet.id, room_id=room.id,
        appointment_date=fields.Datetime.to_datetime(today) + timedelta(days=1, hours=5)))
    visit.action_confirm()
    demo['pashumitra.vaccine'].create(dict(name='Rabies', pet_id=pet.id,
        given=today - timedelta(days=360), due_date=today + timedelta(days=5)))
    env.cr.commit()
for attempt in range(2):
    for key in ['clinic_reminders', 'booster_cron']:
        cron = env.ref('pashumitra_clinic.' + key)
        assert cron.active and cron.nextcall
        result = cron.method_direct_trigger()
        if result is not True:
            raise RuntimeError(result)
        env.cr.commit()
        env.invalidate_all()
        print(key, cron.interval_number, cron.interval_type, cron.nextcall, cron.failure_count)
        assert not cron.failure_count
    queued = env['mail.mail'].search([('email_to', '=', address), ('state', '=', 'outgoing')])
    print('Queued', queued.mapped('subject'))
    assert len(queued) == 2
    assert any('10:30 IST' in mail.body_html for mail in queued)
    assert any('booster' in mail.body_html for mail in queued)
