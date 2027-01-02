"""Single transaction. Use after check_reminders.py in the isolated Indian demo."""
from datetime import timedelta
from odoo import Command, fields

assert env.cr.dbname == 'clinic_final'
assert not env.ref('mail.ir_cron_mail_scheduler_action').active and not env['ir.mail_server'].search_count([])
co = env['res.company'].search([('name', '=', 'PashuMitra Ahmedabad Demo')])
d = env(context=dict(env.context, allowed_company_ids=[co.id], tracking_disable=True,
                     mail_notify_force_send=False, mail_create_nosubscribe=True, tz='Asia/Kolkata'))
co = d.company
marker = 'pashumitra.synthetic.ahmedabad.v1'
tax = co.account_sale_tax_id
assert tax.active and tax.company_id == co and co.chart_template == 'in'
today = (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date()


def ref(key):
    return d.ref('pashumitra_clinic.' + key)


def create(model, **vals):
    return d['pashumitra.' + model].create(vals)


def settle(invoice, channel, fraction=1):
    wizard = d['account.payment.register'].with_context(
        active_model='account.move', active_ids=invoice.ids).create({'clinic_channel': channel})
    wizard.amount = invoice.currency_id.round(invoice.amount_residual * fraction)
    payment = wizard._create_payments()
    assert payment.clinic_channel == channel and payment.move_id.state == 'posted'


def post(pet, items, days=0, channel='upi', source=None):
    if source:
        invoice = d['account.move'].browse(source.action_invoice()['res_id'])
    else:
        invoice = d['account.move'].create(dict(move_type='out_invoice', clinic_pet_id=pet.id,
                                                 partner_id=pet.owner_id.id, currency_id=co.currency_id.id))
    invoice.invoice_date = today - timedelta(days=days)
    if items:
        invoice.invoice_line_ids = [Command.create({
            'product_id': product.id, 'price_unit': price, 'quantity': quantity,
        }) for product, price, quantity in items]
    # Only exercise the local chart's default test tax. No legal rate mapping is assumed.
    invoice.invoice_line_ids.tax_ids = tax
    invoice.action_post()
    if channel and invoice.amount_total:
        settle(invoice, channel, 0.5 if source and source._name == 'pashumitra.stay' else 1)
        pet.owner_id.owner_stage = 'active'
    return invoice


def seed():
    first = d['pashumitra.pet'].search([('company_id', '=', co.id), ('name', '=', 'Chiku')])
    first.ensure_one()
    pets = [first]
    households = [
        ('Arjun Shah', 'Miso', 'cat', 'Persian', 4.1, 'walkin'),
        ('Zoya Mehta', 'Mango', 'dog', 'Labrador', 24, 'whatsapp'),
        ('Nisha Rao', 'Pip', 'dog', 'Beagle', 12.5, 'call'),
        ('Kabir Joshi', 'Tara', 'dog', 'Golden Retriever', 25, 'referral'),
        ('Isha Desai', 'Coco', 'cat', 'Siamese', 4, 'website'),
        ('Aarav Sen', 'Kaju', 'dog', 'Indie', 18.6, 'walkin'),
        ('Leena Bose', 'Lily', 'dog', 'Poodle', 6.5, 'whatsapp'),
    ]
    for name, nickname, species, breed, weight, source in households:
        owner = d['res.partner'].create(dict(name=name, company_id=co.id, city='Ahmedabad',
            state_id=co.state_id.id, country_id=co.country_id.id, owner_stage='enquiry', lead_source=source,
            email=nickname.lower() + '@example.invalid'))
        pets.append(create('pet', name=nickname, species=species, breed=breed, weight_kg=weight,
                           owner_id=owner.id, temperament='reactive' if nickname == 'Pip' else 'calm'))
    create('pet', name='Simba', species='dog', breed='Golden Retriever', weight_kg=28, owner_id=pets[4].owner_id.id)
    vet = d['pashumitra.staff'].search([('company_id', '=', co.id), ('role', '=', 'vet')], limit=1)
    for name in ['Dr Dhruv Patel', 'Dr Asha Jain']:
        create('staff', name=name, role='vet')
    groomers = [create('staff', name=name, role='groomer', is_senior=i == 0)
                for i, name in enumerate(['Riya Desai', 'Karan Roy', 'Neha Shah', 'Ishaan Shah'])]
    room = create('room', name='Consultation 2', room_type='consultation', code='C2')
    bay = create('room', name='Grooming bay', room_type='grooming', code='GB')
    for index, pet in enumerate(pets[:4]):
        visit = create('appointment', pet_id=pet.id, appointment_date=fields.Datetime.to_datetime(today)
                       - timedelta(days=1) + timedelta(hours=5 + index), staff_id=vet.id, room_id=room.id)
        visit.action_confirm()
        visit.action_done()
        create('visit', appointment_id=visit.id, pet_id=pet.id, vet_id=vet.id, visit_date=today - timedelta(days=1),
               symptoms='Routine review', diagnosis='Healthy', weight_kg=pet.weight_kg, prescription='No medication')
        if index == 0:
            post(pet, [(ref('puppy_product'), 4500, 1)], 1)
        elif index == 1:
            post(pet, [(ref('annual_product'), 8000, 1)], 1)
        else:
            post(pet, [(ref('consult_product'), 650, 1)], 1)
    for i in (2, 3):
        visit = create('appointment', pet_id=pets[i].id, service_type='grooming', staff_id=groomers[0].id,
                       room_id=bay.id, appointment_date=fields.Datetime.to_datetime(today) + timedelta(hours=2 + i))
        visit.action_confirm()
        visit.action_done()
        post(pets[i], [], channel='card', source=visit)
    post(first, [(ref('core_product'), 750, 1), (ref('checkup_product'), 650, 1)])
    for index, kennel in [(1, 'cat1'), (3, 'dog1'), (4, 'dog2'), (5, 'cat2')]:
        stay = create('stay', pet_id=pets[index].id, kennel_id=ref(kennel).id, arrival=today,
                      departure=today + timedelta(days=2 + index % 3),
                      diet='Bring own food' if index == 3 else 'Two measured meals',
                      medication='Morning medication per owner instructions' if index == 3 else False)
        stay.action_in()
        stay.care_ids[0].breakfast = True
        post(pets[index], [], channel='upi' if index != 5 else None, source=stay)
    warehouse = d['stock.warehouse'].search([('company_id', '=', co.id)])
    supplies = []
    for name, price, stock in [('Coat care rinse', 380, 12), ('Dental gel', 210, 8), ('Pet wipes', 150, 6)]:
        item = d['product.product'].create(dict(name=name, company_id=co.id, is_storable=True,
            clinic_service='pharmacy', tracking='lot', use_expiration_date=True, standard_price=price / 2,
            list_price=price, taxes_id=[Command.set(tax.ids)]))
        lot = d['stock.lot'].create(dict(name='PM-00' + str(len(supplies) + 1), product_id=item.id,
            expiration_date=fields.Datetime.now() + timedelta(days=10 if stock == 6 else 120)))
        quant = d['stock.quant'].with_context(inventory_mode=True).create(dict(product_id=item.id,
            location_id=warehouse.lot_stock_id.id, lot_id=lot.id, inventory_quantity=stock))
        quant.action_apply_inventory()
        assert item.qty_available == stock
        supplies.append(item)
    post(pets[1], [(ref('consult_product'), 650, 1), (supplies[0], 380, 2), (supplies[1], 210, 1)])
    post(pets[2], [(supplies[1], 210, 3), (supplies[2], 150, 1)], 3, 'card')
    post(pets[3], [(supplies[1], 210, 2), (supplies[2], 150, 2)], 0, 'upi')
    assert [item.qty_available for item in supplies] == [10, 2, 3]
    env['ir.config_parameter'].create({'key': marker, 'value': str(today)})


if not env['ir.config_parameter'].search_count([('key', '=', marker)]):
    seed()
for period in ('day', 'week', 'month'):
    board = d['pashumitra.dashboard'].new({'period': period, 'as_of': today})
    print(period, board.revenue, board.outstanding, board.occupancy, board.conversion)
print('Invoices', d['account.move'].search_count([('company_id', '=', co.id), ('clinic_pet_id', '!=', False)]))
env.cr.commit()
