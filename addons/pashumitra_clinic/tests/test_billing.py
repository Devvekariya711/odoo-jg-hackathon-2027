from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestBilling(TransactionCase):
    def test_billing(self):
        pet = self.env.ref('pashumitra_clinic.demo_pet_rocky')
        stay = self.env['pashumitra.stay'].create({
            'pet_id': pet.id, 'arrival': '2027-04-01', 'departure': '2027-04-04',
            'kennel_id': self.env.ref('pashumitra_clinic.dog1').id})
        bill = self.env['account.move'].browse(stay.action_invoice()['res_id'])
        self.assertEqual(stay.action_invoice()['res_id'], bill.id)
        self.assertEqual(bill.amount_untaxed, 2700)
        self.assertEqual(bill.currency_id, self.env.ref('base.INR'))
        # Exercise the installed test company's tax configuration only.
        tax = self.env['account.tax'].search([('company_id', '=', self.env.company.id),
                                               ('type_tax_use', '=', 'sale')], limit=1)
        product = self.env['product.product'].create({
            'name': 'Test clinic supply', 'is_storable': True, 'clinic_service': 'pharmacy'})
        stock = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        self.env['stock.quant']._update_available_quantity(product, stock, 3)
        bill.write({'invoice_line_ids': [
            Command.create({'product_id': self.env.ref('pashumitra_clinic.annual_product').id,
                            'price_unit': 8000, 'quantity': 1}),
            Command.create({'product_id': product.id, 'price_unit': 100, 'quantity': 2})]})
        bill.invoice_line_ids.tax_ids = tax
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
        self.assertEqual(bill.invoice_line_ids.filtered(lambda l: l.product_id == product).discount, 10)
        self.assertEqual(stay.balance, bill.amount_residual)
        usage = self.env["pashumitra.benefit"].search([("service_line_id", "in", bill.invoice_line_ids.ids)])
        self.assertEqual((usage.benefit, usage.discount), ("pharmacy", 10))
        self.assertEqual(product.qty_available, 1)
        with self.assertRaises(UserError):
            bill.button_draft()
        self.assertEqual(product.qty_available, 1)
        product.product_tmpl_id._clinic_alerts()
        self.assertTrue(product.product_tmpl_id.activity_ids)
        register = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({'clinic_channel': 'upi'})
        register.amount = bill.amount_total / 2
        payment = register._create_payments()
        self.assertEqual(payment.clinic_channel, 'upi')
        self.assertEqual(payment.amount, bill.amount_total / 2)

    def test_owner_to_dashboard(self):
        owner = self.env['res.partner'].create({'name': 'Clinic flow', 'owner_stage': 'enquiry',
                                                 'phone': '+91 90000 02222'})
        pet = self.env['pashumitra.pet'].create({'name': 'Mango', 'owner_id': owner.id, 'species': 'dog'})
        vet = self.env.ref('pashumitra_clinic.demo_staff_vet_ananya')
        apt = self.env['pashumitra.appointment'].create({
            'pet_id': pet.id, 'staff_id': vet.id, 'room_id': self.env.ref('pashumitra_clinic.demo_room_cr1').id,
            'appointment_date': '2027-01-02 04:30:00'})
        apt.action_confirm()
        apt.action_done()
        self.env['pashumitra.visit'].create(dict(pet_id=pet.id, appointment_id=apt.id, vet_id=vet.id,
                                                 weight_kg=7, symptoms='Checkup', diagnosis='Healthy'))
        owner.owner_stage = 'active'
        self.assertTrue(owner.clinic_enquiry)
        stay = self.env['pashumitra.stay'].create({
            'pet_id': pet.id, 'arrival': '2027-01-02', 'departure': '2027-01-05',
            'kennel_id': self.env.ref('pashumitra_clinic.dog1').id})
        stay.action_in()
        bill = self.env['account.move'].browse(stay.action_invoice()['res_id'])
        bill.invoice_line_ids.tax_ids = self.env['account.tax'].search([
            ('company_id', '=', self.env.company.id), ('type_tax_use', '=', 'sale')], limit=1)
        bill.action_post()
        for period in ('day', 'week', 'month'):
            board = self.env['pashumitra.dashboard'].new({'period': period, 'as_of': bill.invoice_date})
            self.assertGreaterEqual(board.revenue, bill.amount_untaxed)
            self.assertIn('Boarding', board.report)
            self.assertIn('Clinic flow', board.report)
        self.assertIn('1/8 dogs', self.env['pashumitra.dashboard'].new({'as_of': stay.arrival}).occupancy)

    def test_batch_expiry(self):
        product = self.env['product.product'].create({
            'name': 'Tracked supply', 'is_storable': True, 'tracking': 'lot',
            'use_expiration_date': True, 'clinic_service': 'pharmacy', 'clinic_minimum': 1})
        lot = self.env['stock.lot'].create({
            'name': 'CLINIC-EXP', 'product_id': product.id,
            'expiration_date': fields.Datetime.now() + timedelta(days=5)})
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, 8, lot_id=lot)
        product.product_tmpl_id._clinic_alerts()
        self.assertTrue(any('CLINIC-EXP' in (a.note or '') for a in product.product_tmpl_id.activity_ids))
        lot.expiration_date = fields.Datetime.now() - timedelta(days=1)
        bill = self.env['account.move'].browse(
            self.env.ref('pashumitra_clinic.demo_appointment_rocky_checkup').action_invoice()['res_id'])
        bill.invoice_line_ids.write({'product_id': product.id, 'price_unit': 100})
        bill.invoice_line_ids.tax_ids = self.env['account.tax'].search([
            ('company_id', '=', self.env.company.id), ('type_tax_use', '=', 'sale')], limit=1)
        with self.assertRaisesRegex(UserError, 'expired'), self.env.cr.savepoint():
            bill.action_post()
        self.assertEqual(product.qty_available, 8)
        self.assertEqual(bill.state, 'draft')

    def test_entitlements(self):
        pet = self.env.ref('pashumitra_clinic.demo_pet_rocky')
        tax = self.env['account.tax'].search([('company_id', '=', self.env.company.id),
                                               ('type_tax_use', '=', 'sale')], limit=1)

        def sell(items, date):
            invoice = self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': pet.owner_id.id, 'clinic_pet_id': pet.id,
                'currency_id': self.env.ref('base.INR').id, 'invoice_date': date,
                'invoice_line_ids': [Command.create({
                    'product_id': self.env.ref('pashumitra_clinic.' + key + '_product').id,
                    'quantity': 1, 'price_unit': 100, 'tax_ids': [Command.set(tax.ids)]}) for key in items]})
            invoice.action_post()
            return invoice

        today = fields.Date.today()
        start = today.replace(day=1) - timedelta(days=366)
        purchase = sell(['annual', 'puppy'], start)
        lines = ['core'] * 3 + ['deworm', 'checkup', 'checkup', 'bath', 'consult', 'consult', 'booster']
        covered = sell(lines, start + timedelta(days=1))
        self.assertEqual(covered.amount_total, 0)
        self.assertEqual(len(self.env['pashumitra.benefit'].search([
            ('plan_line_id', 'in', purchase.invoice_line_ids.ids)])), 10)
        full = sell(['core', 'deworm', 'checkup', 'bath', 'consult', 'booster', 'groom'], today)
        self.assertFalse(any(full.invoice_line_ids.mapped('discount')))
        with self.assertRaises(UserError):
            purchase.button_draft()

    def test_enquiry_scope(self):
        dashboard = self.env['pashumitra.dashboard']
        initial = int(dashboard.new({}).conversion.split('/')[1].split()[0])
        owner = self.env['res.partner'].create({'name': 'Shared enquiry', 'owner_stage': 'enquiry'})
        self.assertEqual(owner.clinic_enquiry_company_id, self.env.company)
        self.assertEqual(int(dashboard.new({}).conversion.split('/')[1].split()[0]), initial + 1)
        owner.clinic_enquiry_company_id = self.env['res.company'].create({'name': 'Different clinic'})
        self.assertEqual(int(dashboard.new({}).conversion.split('/')[1].split()[0]), initial)
