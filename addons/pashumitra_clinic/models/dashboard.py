from collections import Counter
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models

from .billing import SERVICES


class Partner(models.Model):
    _inherit = 'res.partner'

    clinic_enquiry_company_id = fields.Many2one('res.company', copy=False, readonly=True)
    clinic_enquiry = fields.Boolean(copy=False, readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        leads = partners.filtered(lambda p: p.owner_stage == 'enquiry')
        if leads:
            leads.write({'clinic_enquiry': True, 'clinic_enquiry_company_id': self.env.company.id})
        return partners

    def write(self, vals):
        if vals.get('owner_stage') == 'enquiry':
            vals = dict(vals, clinic_enquiry=True, clinic_enquiry_company_id=self.env.company.id)
        elif vals.get('owner_stage') == 'active':
            leads = self.filtered(lambda p: p.owner_stage == 'enquiry')
            if leads:
                super(Partner, leads).write({'clinic_enquiry': True})
        return super().write(vals)


def clinic_today(record):
    return (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date()


class Dashboard(models.TransientModel):
    _name = 'pashumitra.dashboard'
    _description = 'Clinic dashboard'

    period = fields.Selection([('day', 'Today'), ('week', 'Week to date'), ('month', 'Month to date')],
                              default='month', required=True)
    as_of = fields.Date(default=clinic_today, required=True, string='Through')
    report = fields.Html(compute='_report', sanitize=True)
    revenue = fields.Float(compute='_report', string='Net invoiced (₹)')
    outstanding = fields.Float(compute='_report', string='Open invoices now (₹)')
    occupancy = fields.Char(compute='_report', string='Kennels booked')
    conversion = fields.Char(compute='_report', string='Enquiries paid · lifetime')

    def _compute_display_name(self):
        for board in self:
            board.display_name = self.env._("Clinic dashboard")

    @api.depends('period', 'as_of')
    @api.depends_context('company')
    def _report(self):
        for dashboard in self:
            end = dashboard.as_of or clinic_today(self)
            start = {'day': end, 'week': end - timedelta(days=end.weekday()),
                     'month': end.replace(day=1)}.get(dashboard.period, end)
            company = self.env.company
            domain = [('company_id', '=', company.id), ('clinic_pet_id', '!=', False),
                      ('state', '=', 'posted'), ('currency_id', '=', self.env.ref('base.INR').id)]
            invoices = self.env['account.move']
            period = invoices.search(domain + [('move_type', 'in', ['out_invoice', 'out_refund']),
                                                ('invoice_date', '>=', start), ('invoice_date', '<=', end)])
            revenue, units, debt = Counter(), Counter(), Counter()
            for bill in period:
                sign = -1 if bill.move_type == 'out_refund' else 1
                for line in bill.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
                    revenue[line.clinic_service] += sign * line.price_subtotal
                    if line.clinic_service == 'pharmacy':
                        units[line.product_id] += sign * line.quantity
            dashboard.revenue = sum(revenue.values())
            customers = domain + [('move_type', '=', 'out_invoice')]
            for bill in invoices.search(customers + [('amount_residual', '>', 0)]):
                debt[bill.partner_id] += bill.amount_residual
            dashboard.outstanding = sum(debt.values())
            occupied = self.env['pashumitra.stay'].search([
                ('company_id', '=', company.id), ('arrival', '<=', end), ('departure', '>', end),
                ('state', '!=', 'cancelled')]).kennel_id
            dogs = len(occupied.filtered(lambda k: k.species == 'dog'))
            dashboard.occupancy = f'{dogs}/8 dogs · {len(occupied) - dogs}/4 cats'
            leads = self.env['res.partner'].search([
                '|', ('company_id', '=', company.id), '&', ('company_id', '=', False),
                '|', ('clinic_enquiry_company_id', '=', company.id), ('pet_ids.company_id', '=', company.id),
                '|', ('clinic_enquiry', '=', True),
                ('owner_stage', '=', 'enquiry')])
            paid = invoices.search(customers + [('partner_id', 'in', leads.ids),
                                               ('payment_state', '=', 'paid'), ('amount_total', '>', 0)]).partner_id
            dashboard.conversion = f'{len(paid)} / {len(leads)}' + (
                f' · {len(paid) / len(leads):.0%}' if leads else '')

            def table(title, rows):
                body = Markup('').join(Markup('<tr><td>%s</td><td class="text-end">%s</td></tr>') % row
                                       for row in rows)
                return Markup('<h4>%s</h4><table class="table table-sm"><tbody>%s</tbody></table>') % (
                    title, body or Markup('<tr><td>No records</td></tr>'))

            dashboard.report = (
                table('Net sales excluding tax · %s to %s' % (start, end),
                      [(dict(SERVICES).get(key, 'Other'), f'₹{value:,.2f}') for key, value in revenue.most_common()])
                + table('Pharmacy · units sold', [(p.display_name, f'{qty:g}') for p, qty in units.most_common(10)])
                + table('Outstanding by customer · all dates',
                        [(p.display_name, f'₹{amount:,.2f}') for p, amount in debt.most_common()]))
