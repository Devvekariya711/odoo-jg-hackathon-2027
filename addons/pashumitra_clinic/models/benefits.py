from dateutil.relativedelta import relativedelta

from odoo import fields, models
from odoo.exceptions import UserError


PUPPY_LIMITS = {'core': 3, 'deworm': 1, 'checkup': 2, 'bath': 1}
ANNUAL = {'consult', 'booster', 'pharmacy'}


class Benefit(models.Model):
    _name = 'pashumitra.benefit'
    _description = 'Package usage'
    _order = 'id desc'
    _rec_name = 'product_id'

    plan_line_id = fields.Many2one('account.move.line', string='Package sale', required=True, ondelete='restrict', index=True)
    service_line_id = fields.Many2one('account.move.line', string='Usage line', required=True, ondelete='restrict')
    company_id = fields.Many2one(related='plan_line_id.company_id', store=True)
    pet_id = fields.Many2one(related='plan_line_id.move_id.clinic_pet_id', store=True)
    plan_id = fields.Many2one(related='plan_line_id.product_id', string='Package')
    product_id = fields.Many2one(related='service_line_id.product_id')
    invoice_id = fields.Many2one(related='service_line_id.move_id')
    used_on = fields.Date(related='invoice_id.invoice_date')
    benefit = fields.Char(required=True)
    slot = fields.Integer()
    discount = fields.Float(required=True)
    _one_line = models.Constraint('UNIQUE(service_line_id)', 'Benefit already applied.')
    _capacity = models.UniqueIndex(
        '(plan_line_id, benefit, slot) WHERE slot > 0',
        'This package unit has just been used. Refresh and check the remaining balance.')


class PackageInvoice(models.Model):
    _inherit = 'account.move'

    def _clinic_benefits(self, lines):
        self.ensure_one()
        date = self.invoice_date or fields.Date.context_today(self)
        ledger = self.env['pashumitra.benefit'].sudo()
        pending = []
        for line in lines.filtered(lambda item: item.clinic_service in PUPPY_LIMITS or item.clinic_service in ANNUAL):
            key = line.clinic_service
            kind = 'annual' if key in ANNUAL else 'puppy'
            domain = [('company_id', '=', self.company_id.id), ('move_id.clinic_pet_id', '=', self.clinic_pet_id.id),
                      ('move_id.state', '=', 'posted'), ('move_id.payment_state', '!=', 'reversed'), ('move_id.move_type', '=', 'out_invoice'),
                      ('move_id.invoice_date', '<=', date), ('clinic_service', '=', kind)]
            if kind == 'annual':
                domain.append(('move_id.invoice_date', '>', date - relativedelta(years=1)))
            plans = self.env['account.move.line'].search(domain, order='id') | lines.filtered(
                lambda item: item.clinic_service == kind)
            for plan in plans:
                limit = PUPPY_LIMITS.get(key)
                slot = 0
                if limit:
                    used = ledger.search_count([('plan_line_id', '=', plan.id), ('benefit', '=', key)])
                    used += sum(row['plan_line_id'] == plan.id and row['benefit'] == key for row in pending)
                    if used >= limit:
                        continue
                    slot = used + 1
                if key != 'pharmacy' and line.quantity != 1:
                    raise UserError(self.env._('Enter one covered service per invoice line.'))
                rate = 10 if key == 'pharmacy' else 100
                if line.discount > rate:
                    raise UserError(self.env._('Remove the conflicting manual discount before applying coverage.'))
                line.discount = rate
                pending.append(dict(plan_line_id=plan.id, service_line_id=line.id,
                                    benefit=key, slot=slot, discount=rate))
                break
        return pending

    def button_draft(self):
        if self.env['pashumitra.benefit'].sudo().search_count([
                '|', ('plan_line_id.move_id', 'in', self.ids), ('service_line_id.move_id', 'in', self.ids)]):
            raise UserError(self.env._('Package usage is recorded. Use a credit note instead of resetting.'))
        return super().button_draft()
