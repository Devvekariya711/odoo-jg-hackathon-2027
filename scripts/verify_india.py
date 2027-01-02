"""Exercise native localized taxes, invoice balances and stock. Always roll back."""
from odoo import Command, fields

assert env.cr.dbname == 'clinic_final'
company = env['res.company'].search([('name', '=', 'PashuMitra Ahmedabad Demo')])
demo = env(context=dict(env.context, allowed_company_ids=[company.id], tracking_disable=True,
                        mail_notify_force_send=False, tz='Asia/Kolkata'))
company = demo.company
tax = company.account_sale_tax_id
assert company.chart_template == 'in' and company.currency_id.name == 'INR'
assert not env.ref('mail.ir_cron_mail_scheduler_action').active
owner = demo['res.partner'].create(dict(name='Test Clinic Household', company_id=company.id,
                                       country_id=company.country_id.id, state_id=company.state_id.id))
pet = demo['pashumitra.pet'].create(dict(name='Test Dog', species='dog', owner_id=owner.id))
stay = demo['pashumitra.stay'].create(dict(
    pet_id=pet.id, kennel_id=demo.ref('pashumitra_clinic.dog8').id,
    arrival='2033-01-01', departure='2033-01-04'))
bill = demo['account.move'].browse(stay.action_invoice()['res_id'])
bill.invoice_line_ids.tax_ids = tax
bill.action_post()
assert bill.company_id == company and bill.amount_untaxed == 2700
assert bill.amount_tax == bill.currency_id.round(2700 * sum(tax.children_tax_ids.mapped('amount')) / 100)
assert set(bill.line_ids.tax_line_id.ids) == set(tax.children_tax_ids.ids)
assert bill.currency_id.is_zero(sum(bill.line_ids.mapped('balance')))
print('SPLIT', [(line.tax_line_id.name, line.credit) for line in bill.line_ids if line.tax_line_id])
for channel in ('upi', 'card'):
    register = demo['account.payment.register'].with_context(
        active_model='account.move', active_ids=bill.ids).create({'clinic_channel': channel})
    register.amount = bill.amount_total / 2
    payment = register._create_payments()
    print('PART', channel, payment.amount, payment.state, stay.balance, bill.payment_state)
    assert payment.clinic_channel == channel and payment.amount == bill.amount_total / 2
    assert stay.balance == (bill.amount_total / 2 if channel == 'upi' else 0)
    assert payment.move_id.state == 'posted' and not sum(payment.move_id.line_ids.mapped('balance'))

warehouse = demo['stock.warehouse'].search([('company_id', '=', company.id)])
product = demo['product.product'].create(dict(name='Sample pack', company_id=company.id,
    is_storable=True, clinic_service='pharmacy', standard_price=60))
demo['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, 8)
codes = ['consult', 'booster', 'groom', 'vaccine', 'puppy', 'annual']
items = [demo.ref('pashumitra_clinic.' + key + '_product') for key in codes] + [product]
invoice = demo['account.move'].create({
    'move_type': 'out_invoice', 'partner_id': owner.id, 'clinic_pet_id': pet.id,
    'invoice_line_ids': [Command.create({'product_id': item.id, 'price_unit': item.lst_price or 250,
                        'quantity': 2 if item == product else 1, 'tax_ids': [Command.set(tax.ids)]}) for item in items]})
invoice.action_post()
assert set(invoice.invoice_line_ids.mapped('clinic_service')) == set(codes + ['pharmacy'])
assert invoice.currency_id.is_zero(sum(invoice.line_ids.mapped('balance')))
moves = demo['stock.move'].search([('product_id', '=', product.id), ('state', '=', 'done')])
print('DISPATCH', product.qty_available, moves.quantity, moves.value)
assert product.qty_available == 6 and moves.quantity == 2 and abs(moves.value) == 120
html, _ = demo['ir.actions.report']._render_qweb_html('account.account_invoices', invoice.ids)
assert b'Pharmacy' in html and b'Grooming' in html
env.cr.rollback()
print('PASS · demo-only GST calculation and category labels, deposit, balance and stock')
