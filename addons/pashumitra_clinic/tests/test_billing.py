from odoo import Command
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
