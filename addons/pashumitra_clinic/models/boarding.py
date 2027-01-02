from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


def exclusive(resource):
    return models.Constraint(
        f"""EXCLUDE USING gist (int8range({resource},{resource},'[]') WITH &&,
        int8range(company_id,company_id,'[]') WITH &&, daterange(arrival,departure,'[)') WITH &&)
        WHERE (state != 'cancelled')""", 'Kennel or pet already booked for this period.')


class Kennel(models.Model):
    _name = 'pashumitra.kennel'
    _description = 'Kennel'

    name = fields.Char(required=True)
    species = fields.Selection([('dog', 'Dog'), ('cat', 'Cat')], required=True)


class Stay(models.Model):
    _name = 'pashumitra.stay'
    _description = 'Boarding stay'
    _rec_name = 'pet_id'
    _order = 'arrival desc'
    _check_company_auto = True

    pet_id = fields.Many2one('pashumitra.pet', required=True, check_company=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    arrival = fields.Date(required=True, default=fields.Date.context_today)
    departure = fields.Date(required=True)
    available_ids = fields.Many2many('pashumitra.kennel', compute='_available')
    kennel_id = fields.Many2one('pashumitra.kennel', required=True, ondelete='restrict')
    diet = fields.Text()
    medication = fields.Text()
    state = fields.Selection([('reserved', 'Reserved'), ('in', 'Checked in'), ('out', 'Checked out'),
                              ('cancelled', 'Cancelled')], default='reserved', required=True, copy=False)
    care_ids = fields.One2many('pashumitra.care', 'stay_id')
    total = fields.Float(compute='_price', string='Total (₹)')
    half = fields.Float(compute='_price', string='50% deposit (₹)')
    _kennel = exclusive('kennel_id')
    _pet = exclusive('pet_id')
    _range = models.Constraint('CHECK(departure > arrival)', 'Select at least one night.')

    @api.depends('arrival', 'departure')
    def _price(self):
        for stay in self:
            stay.total = 900 * max(0, (stay.departure - stay.arrival).days) if stay.arrival and stay.departure else 0
            stay.half = stay.total / 2

    @api.depends('pet_id.species', 'arrival', 'departure', 'company_id')
    def _available(self):
        for stay in self:
            stay.available_ids = False
            if stay.arrival and stay.departure and stay.pet_id:
                busy = self.search([('company_id', '=', stay.company_id.id), ('state', '!=', 'cancelled'),
                                    ('arrival', '<', stay.departure), ('departure', '>', stay.arrival)])
                stay.available_ids = self.env['pashumitra.kennel'].search([
                    ('species', '=', stay.pet_id.species)]) - (busy - stay._origin).kennel_id

    @api.onchange('pet_id')
    def _diet(self):
        self.diet = self.pet_id.feeding_notes
        self.kennel_id = False

    @api.constrains('kennel_id', 'pet_id', 'arrival', 'departure')
    def _validate_stay(self):
        for stay in self:
            if stay.pet_id.species != stay.kennel_id.species or stay.arrival >= stay.departure:
                raise ValidationError(self.env._('Choose a matching kennel and a later checkout date.'))

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([dict(vals, state='reserved') for vals in vals_list])

    def write(self, vals):
        for stay in self:
            if stay.state != 'reserved' and {'arrival', 'departure', 'pet_id', 'kennel_id', 'company_id'} & vals.keys():
                raise ValidationError(self.env._('Only reservations can be rescheduled.'))
            if 'state' in vals and vals['state'] not in {'reserved': ('in', 'cancelled'), 'in': ('out',)}.get(stay.state, ()):
                raise ValidationError(self.env._('Invalid boarding transition.'))
        result = super().write(vals)
        if vals.get('state') == 'in':
            self.env['pashumitra.care'].create([
                {'stay_id': stay.id, 'day': stay.arrival + timedelta(days=i)}
                for stay in self for i in range((stay.departure - stay.arrival).days)])
        return result

    def action_in(self):
        self.write({'state': 'in'})

    def action_out(self):
        self.write({'state': 'out'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})


class Care(models.Model):
    _name = 'pashumitra.care'
    _description = 'Daily boarding checklist'
    _order = 'day, id'
    _rec_name = 'day'

    stay_id = fields.Many2one('pashumitra.stay', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='stay_id.company_id', store=True)
    pet_id = fields.Many2one(related='stay_id.pet_id')
    kennel_id = fields.Many2one(related='stay_id.kennel_id')
    day = fields.Date(required=True)
    diet = fields.Text(related='stay_id.diet')
    medication = fields.Text(related='stay_id.medication')
    breakfast = fields.Boolean()
    dinner = fields.Boolean()
    walk = fields.Boolean()
    meds = fields.Boolean(string='Medication given')
    photo = fields.Image(max_width=1024, max_height=1024)
    _unique = models.Constraint('UNIQUE(stay_id, day)', 'One checklist per day.')

    @api.constrains('stay_id', 'day')
    def _check_day(self):
        for line in self:
            if not line.stay_id.arrival <= line.day < line.stay_id.departure:
                raise ValidationError(self.env._('Care must fall within the stay.'))
