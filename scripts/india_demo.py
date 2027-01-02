"""Run via Odoo shell only in the dedicated synthetic database (see DEMO.md)."""
from odoo import Command

if env.cr.dbname != 'clinic_final':
    raise RuntimeError('This fixture is reserved for the clinic_final demo database.')
if env['ir.mail_server'].search_count([]):
    raise RuntimeError('Use an isolated database without outgoing mail servers.')
env.ref('mail.ir_cron_mail_scheduler_action').active = False
name = 'PashuMitra Ahmedabad Demo'
company = env['res.company'].search([('name', '=', name)])
if not company:
    company = env['res.company'].create({
        'name': name, 'country_id': env.ref('base.in').id,
        'state_id': env.ref('base.state_in_gj').id, 'city': 'Ahmedabad',
        'zip': '380015', 'currency_id': env.ref('base.INR').id,
    })
    env.ref('base.user_admin').write({'company_ids': [Command.link(company.id)]})
    if not company.chart_template:
        env['account.chart.template'].try_loading('in', company, install_demo=False)
assert company.chart_template == 'in' and company.currency_id.name == 'INR'
demo = env(context=dict(env.context, allowed_company_ids=[company.id], tracking_disable=True,
                        mail_create_nosubscribe=True, mail_notify_force_send=False, tz='Asia/Kolkata'))
company = demo.company
if not company.vat:
    # Reuse the official localization fixture only in this isolated demo database.
    company.write({"vat": env.ref("base.partner_demo_company_in").vat,
                   "l10n_in_gst_registration_type": "regular"})
if not demo["stock.warehouse"].search_count([("company_id", "=", company.id)]):
    demo["stock.warehouse"].create({"name": "Ahmedabad Clinic", "code": "PMIN", "company_id": company.id})
tax = company.account_sale_tax_id
assert tax.company_id == company and tax.type_tax_use == 'sale'
assert tax.active and len(tax.children_tax_ids) == 2
print('COMPANY', company.id, company.name, company.chart_template, company.currency_id.name)
print('DEMO SALES TAX', tax.name, [(t.name, t.amount) for t in tax.children_tax_ids])
print('WAREHOUSE', demo['stock.warehouse'].search([('company_id', '=', company.id)]).name)
env.cr.commit()
