from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

SERVICES = [('consult', 'Consultation'), ('vaccine', 'Vaccination'), ('groom', 'Grooming'),
            ('boarding', 'Boarding'), ('puppy', 'Puppy Starter'), ('annual', 'Annual Wellness'),
            ('pharmacy', 'Pharmacy'), ('food', 'Pet food')]


class Product(models.Model):
    _inherit = 'product.template'

    clinic_service = fields.Selection(SERVICES, string='Clinic category')
    clinic_minimum = fields.Float(string='Low stock threshold', default=5)

    @api.model
    def _clinic_alerts(self):
        managers = self.env.ref('pashumitra_clinic.group_pashumitra_manager').user_ids
        for company in self.env['res.company'].search([]):
            products = self.with_company(company).with_context(allowed_company_ids=[company.id]).search([
                ('company_id', 'in', [False, company.id]), ('clinic_service', 'in', ['pharmacy', 'food'])])
            for product in products:
                issues = []
                if product.qty_available <= product.clinic_minimum:
                    issues.append(self.env._('Low stock · %s on hand', product.qty_available))
                lots = product.env['stock.lot'].search([
                    ('company_id', 'in', [False, company.id]), ('product_id', 'in', product.product_variant_ids.ids),
                    ('expiration_date', '<=', fields.Datetime.now() + timedelta(days=14))])
                for lot in lots.filtered(lambda item: item.product_qty > 0):
                    issues.append(self.env._('Batch %s expires %s', lot.name, lot.expiration_date))
                if not issues:
                    continue
                summary = self.env._('Clinic inventory · %s', company.name)
                for user in managers.filtered(lambda u: company in u.company_ids and u.active):
                    existing = product.activity_ids.filtered(lambda a: a.user_id == user and a.summary == summary)
                    note = ' · '.join(issues)
                    if existing:
                        existing.write({'note': note})
                    else:
                        product.activity_schedule('mail.mail_activity_data_todo', summary=summary,
                                                  note=note, user_id=user.id)


class InvoiceLine(models.Model):
    _inherit = 'account.move.line'

    clinic_service = fields.Selection(related='product_id.clinic_service', store=True, depends=['product_id'])


class Invoice(models.Model):
    _inherit = 'account.move'

    clinic_pet_id = fields.Many2one('pashumitra.pet', string='Clinic pet', check_company=True, ondelete='restrict')
    clinic_stay_id = fields.Many2one('pashumitra.stay', copy=False, check_company=True, ondelete='restrict')
    clinic_appointment_id = fields.Many2one('pashumitra.appointment', copy=False, check_company=True, ondelete='restrict')
    _stay_once = models.UniqueIndex("(clinic_stay_id) WHERE state != 'cancel' AND move_type = 'out_invoice'")
    _appointment_once = models.UniqueIndex("(clinic_appointment_id) WHERE state != 'cancel' AND move_type = 'out_invoice'")

    @api.constrains('clinic_pet_id', 'clinic_stay_id', 'clinic_appointment_id', 'partner_id')
    def _check_clinic_partner(self):
        for bill in self:
            if (bill.clinic_pet_id and bill.clinic_pet_id.owner_id != bill.partner_id) or any(
                    record and record.pet_id != bill.clinic_pet_id
                    for record in (bill.clinic_stay_id, bill.clinic_appointment_id)):
                raise ValidationError(self.env._('Invoice, pet and clinic record must belong to the same owner.'))

    def _post(self, soft=True):
        for bill in self.filtered(lambda b: b.clinic_pet_id and b.move_type == 'out_invoice'):
            if bill.currency_id != self.env.ref('base.INR'):
                raise UserError(self.env._('Clinic invoices require INR.'))
            bill._check_clinic_partner()
            lines = bill.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
            if not lines or any(not l.clinic_service or l.quantity <= 0 for l in lines):
                raise UserError(self.env._('Select a clinic category and positive quantity for each product.'))
            if any(not l.tax_ids for l in lines):
                raise UserError(self.env._('Configure the applicable GST or exempt tax on every line.'))
            if bill.clinic_stay_id and bill.clinic_stay_id.state == 'cancelled':
                raise UserError(self.env._('Cannot bill cancelled boarding.'))
            if 'pharmacy' in lines.mapped('clinic_service'):
                date = bill.invoice_date or fields.Date.context_today(bill)
                plan = self.env['account.move.line'].search_count([
                    ('move_id.clinic_pet_id', '=', bill.clinic_pet_id.id), ('move_id.state', '=', 'posted'),
                    ('move_id.move_type', '=', 'out_invoice'), ('clinic_service', '=', 'annual'),
                    ('move_id.invoice_date', '>', date - relativedelta(years=1)), ('move_id.invoice_date', '<=', date)])
                if plan or 'annual' in lines.mapped('clinic_service'):
                    for line in lines.filtered(lambda l: l.clinic_service == 'pharmacy' and l.discount < 10):
                        line.discount = 10
        posted = super()._post(soft=soft)
        for bill in posted.filtered(lambda b: b.clinic_pet_id and b.move_type == 'out_invoice'):
            for line in bill.invoice_line_ids.filtered(lambda l: l.clinic_service in ('food', 'pharmacy')):
                bill._dispatch_clinic_item(line)
        return posted

    def _dispatch_clinic_item(self, line):
        self.ensure_one()
        product = line.product_id
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)], limit=1)
        if not warehouse or not product.is_storable:
            raise UserError(self.env._('Configure a warehouse and tracked inventory for this product.'))
        move = self.env['stock.move'].with_company(self.company_id).create({
            'product_id': product.id, 'product_uom_qty': line.quantity, 'uom_id': line.product_uom_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'origin': self.name, 'company_id': self.company_id.id,
        })
        move._action_confirm(merge=False)
        move._action_assign()
        if move.state != 'assigned':
            raise UserError(self.env._('Insufficient available stock for %s.', product.display_name))
        for lot in move.move_line_ids.lot_id:
            if lot.expiration_date and lot.expiration_date <= fields.Datetime.now():
                raise UserError(self.env._('Remove expired stock from sale before billing.'))
        move.picked = True
        move._action_done()

    def button_draft(self):
        if any(b.clinic_pet_id and b.state == 'posted' and b.move_type == 'out_invoice'
               and any(l.clinic_service in ('pharmacy', 'food') for l in b.invoice_line_ids) for b in self):
            raise UserError(self.env._('Dispensed items require a credit note and an inventory return.'))
        return super().button_draft()


def invoice_action(record, product, link, quantity=1):
    record.ensure_one()
    record.check_access('read')
    env = record.env
    model = env['account.move'].with_company(record.company_id)
    bill = model.search([(link, '=', record.id), ('state', '!=', 'cancel'), ('move_type', '=', 'out_invoice')], limit=1)
    if not bill:
        if record.state == 'cancelled':
            raise UserError(env._('Cancelled bookings cannot be invoiced.'))
        item = env.ref('pashumitra_clinic.' + product)
        bill = model.create({
            'move_type': 'out_invoice', 'partner_id': record.pet_id.owner_id.id,
            'clinic_pet_id': record.pet_id.id, link: record.id,
            'currency_id': env.ref('base.INR').id,
            'invoice_line_ids': [Command.create({'product_id': item.id, 'quantity': quantity,
                                                 'price_unit': item.lst_price})],
        })
    return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': bill.id,
            'view_mode': 'form', 'views': [(False, 'form')]}


class Stay(models.Model):
    _inherit = 'pashumitra.stay'

    invoice_ids = fields.One2many('account.move', 'clinic_stay_id')
    balance = fields.Float(compute='_balance', string='Balance incl. tax (₹)', groups='account.group_account_invoice')

    @api.depends('invoice_ids.amount_residual', 'invoice_ids.state', 'total')
    def _balance(self):
        for stay in self:
            bills = stay.invoice_ids.filtered(lambda b: b.state == 'posted' and b.move_type == 'out_invoice')
            stay.balance = sum(bills.mapped('amount_residual')) if bills else stay.total

    def action_invoice(self):
        return invoice_action(self, 'boarding_product', 'clinic_stay_id', (self.departure - self.arrival).days)


class Appointment(models.Model):
    _inherit = 'pashumitra.appointment'

    def action_invoice(self):
        product = {'grooming': 'groom_product', 'vaccination': 'vaccine_product'}.get(self.service_type, 'consult_product')
        return invoice_action(self, product, 'clinic_appointment_id')


CHANNELS = [('cash', 'Cash'), ('card', 'Card'), ('upi', 'UPI')]


class Payment(models.Model):
    _inherit = 'account.payment'

    clinic_channel = fields.Selection(CHANNELS, string='Clinic payment channel')


class Register(models.TransientModel):
    _inherit = 'account.payment.register'

    clinic_channel = fields.Selection(CHANNELS, string='Clinic payment channel')

    def _create_payment_vals_from_wizard(self, batch_result):
        return dict(super()._create_payment_vals_from_wizard(batch_result), clinic_channel=self.clinic_channel)

    def _create_payment_vals_from_batch(self, batch_result):
        return dict(super()._create_payment_vals_from_batch(batch_result), clinic_channel=self.clinic_channel)
