import math

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class PashumitraPet(models.Model):
    _name = 'pashumitra.pet'
    _description = 'Pet Profile'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'image.mixin']
    _check_company_auto = True
    _order = 'name, id'
    _rec_names_search = (
        'name',
        'code',
        'owner_name',
        'owner_phone',
        'microchip_no',
        'breed',
        'allergies',
    )

    code = fields.Char(
        string='Pet Code',
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: self.env._('New'),
        index=True,
    )
    name = fields.Char(string='Pet Name', required=True, tracking=True, index=True)
    owner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Owner',
        required=True,
        ondelete='restrict',
        check_company=True,
        tracking=True,
        index=True,
    )
    owner_name = fields.Char(
        string='Owner Name',
        related='owner_id.name',
        store=True,
        readonly=True,
        index=True,
    )
    owner_phone = fields.Char(
        string='Owner Phone',
        related='owner_id.phone',
        store=True,
        readonly=True,
        index=True,
    )
    owner_email = fields.Char(
        string='Owner Email',
        related='owner_id.email',
        readonly=True,
    )
    species = fields.Selection(
        selection=[
            ('dog', 'Dog'),
            ('cat', 'Cat'),
            ('other', 'Other'),
        ],
        string='Species',
        required=True,
        default='dog',
        tracking=True,
    )
    breed = fields.Char(string='Breed', tracking=True, index=True)
    gender = fields.Selection(
        selection=[
            ('male', 'Male'),
            ('female', 'Female'),
            ('unknown', 'Unknown'),
        ],
        string='Gender',
        default='unknown',
    )
    is_neutered = fields.Boolean(string='Neutered / Spayed', default=False)
    date_of_birth = fields.Date(string='Date of Birth', tracking=True)
    age_display = fields.Char(string='Age', compute='_compute_age_display')
    color = fields.Char(string='Coat / Color')
    weight_kg = fields.Float(string='Weight (kg)', digits=(6, 2), tracking=True)
    microchip_no = fields.Char(string='Microchip No.', copy=False, index=True)
    temperament = fields.Selection(
        selection=[
            ('calm', 'Calm'),
            ('shy', 'Shy'),
            ('anxious', 'Anxious'),
            ('reactive', 'Reactive'),
        ],
        string='Temperament',
        required=True,
        default='calm',
        tracking=True,
    )
    allergies = fields.Text(string='Allergies', tracking=True)
    medical_notes = fields.Text(string='Medical Notes')
    feeding_notes = fields.Text(string='Feeding & Diet Notes')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    appointment_ids = fields.One2many(
        comodel_name='pashumitra.appointment',
        inverse_name='pet_id',
        string='Appointments',
    )
    appointment_count = fields.Integer(
        string='Appointments Count',
        compute='_compute_appointment_count',
    )
    attachment_count = fields.Integer(
        string='Certificates / Files',
        compute='_compute_attachment_count',
    )

    _code_unique = models.Constraint(
        'unique(code)',
        'Pet code must be unique.',
    )
    _name_not_blank = models.Constraint(
        "check(btrim(name) <> '')",
        'Pet name cannot be empty.',
    )
    _weight_non_negative = models.Constraint(
        'check(weight_kg >= 0)',
        'Pet weight cannot be negative.',
    )
    _microchip_unique_idx = models.UniqueIndex(
        "(lower(microchip_no)) WHERE microchip_no IS NOT NULL AND microchip_no != ''",
        'Microchip number must be unique.',
    )

    @api.depends('date_of_birth')
    def _compute_age_display(self):
        today = fields.Date.context_today(self)
        for pet in self:
            dob = pet.date_of_birth
            if not dob:
                pet.age_display = False
                continue
            if dob > today:
                pet.age_display = self.env._('Not born yet')
                continue
            delta = relativedelta(today, dob)
            parts = []
            if delta.years:
                parts.append(
                    self.env._('%s yr', delta.years)
                    if delta.years == 1
                    else self.env._('%s yrs', delta.years)
                )
            if delta.months:
                parts.append(
                    self.env._('%s mo', delta.months)
                    if delta.months == 1
                    else self.env._('%s mos', delta.months)
                )
            pet.age_display = ' '.join(parts) if parts else self.env._('Less than 1 mo')

    @api.depends('appointment_ids')
    def _compute_appointment_count(self):
        real_ids = [pet_id for pet_id in self.ids if isinstance(pet_id, int)]
        counts = {}
        if real_ids:
            grouped = self.env['pashumitra.appointment']._read_group(
                domain=[('pet_id', 'in', real_ids)],
                groupby=['pet_id'],
                aggregates=['__count'],
            )
            counts = {pet.id: count for pet, count in grouped}
        for pet in self:
            pet.appointment_count = counts.get(pet.id, 0)

    def _compute_attachment_count(self):
        real_ids = [pet_id for pet_id in self.ids if isinstance(pet_id, int)]
        counts = {}
        if real_ids:
            grouped = self.env['ir.attachment']._read_group(
                domain=[('res_model', '=', self._name), ('res_id', 'in', real_ids)],
                groupby=['res_id'],
                aggregates=['__count'],
            )
            counts = {res_id: count for res_id, count in grouped}
        for pet in self:
            pet.attachment_count = counts.get(pet.id, 0)

    @staticmethod
    def _normalize_microchip(value):
        if isinstance(value, str):
            stripped = value.strip()
            return stripped.upper() or False
        return value

    def _normalize_name(self, value):
        if not isinstance(value, str):
            raise ValidationError(self.env._('Pet name cannot be empty.'))
        stripped = value.strip()
        if not stripped:
            raise ValidationError(self.env._('Pet name cannot be empty.'))
        return stripped

    def _validate_weight(self, value):
        if value is False or value is None:
            return 0.0
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(self.env._('Pet weight must be a number.'))
        if not math.isfinite(value) or not (0 <= value <= 500):
            raise ValidationError(self.env._('Pet weight must be between 0 and 500 kg.'))
        return value

    def _check_company_target(self, company_id):
        if not self.env.su and (
            not company_id or company_id not in self.env.user.company_ids.ids
        ):
            raise AccessError(self.env._('You cannot assign a pet to an unauthorized company.'))

    def _check_linked_read_access(self, model_name, record_id):
        if (
            not self.env.su
            and isinstance(record_id, int)
            and not isinstance(record_id, bool)
            and record_id > 0
        ):
            self.env[model_name].browse(record_id).check_access('read')

    def _flag_owners(self):
        owners_to_flag = self.mapped('owner_id').filtered(lambda owner: not owner.is_pet_owner)
        if owners_to_flag:
            owners_to_flag.write({'is_pet_owner': True})

    @api.model_create_multi
    def create(self, vals_list):
        new_label = self.env._('New')
        prepared = []
        for vals in vals_list:
            row = dict(vals)
            row['name'] = self._normalize_name(row.get('name'))
            if 'company_id' in row:
                self._check_company_target(row['company_id'])
            if row.get('owner_id'):
                self._check_linked_read_access('res.partner', row['owner_id'])
            if 'weight_kg' in row:
                row['weight_kg'] = self._validate_weight(row['weight_kg'])
            if not row.get('code') or row['code'] in ('New', new_label):
                row['code'] = self.env['ir.sequence'].next_by_code('pashumitra.pet') or new_label
            if 'microchip_no' in row:
                row['microchip_no'] = self._normalize_microchip(row['microchip_no'])
            prepared.append(row)
        pets = super().create(prepared)
        pets._flag_owners()
        return pets

    def write(self, vals):
        if 'code' in vals and not self.env.su:
            raise UserError(self.env._('Pet code is sequence-managed and cannot be modified.'))
        if 'company_id' in vals:
            self._check_company_target(vals['company_id'])
        if 'owner_id' in vals and vals['owner_id']:
            self._check_linked_read_access('res.partner', vals['owner_id'])
        updates = dict(vals)
        if 'name' in updates:
            updates['name'] = self._normalize_name(updates['name'])
        if 'weight_kg' in updates:
            updates['weight_kg'] = self._validate_weight(updates['weight_kg'])
        if 'microchip_no' in updates:
            updates['microchip_no'] = self._normalize_microchip(updates['microchip_no'])
        res = super().write(updates)
        if 'company_id' in updates and self.appointment_ids:
            self.appointment_ids._check_company(['pet_id'])
        if 'owner_id' in updates:
            self._flag_owners()
        return res

    def action_view_attachments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Certificates & Files — %s', self.name),
            'res_model': 'ir.attachment',
            'view_mode': 'kanban,list,form',
            'domain': [('res_model', '=', self._name), ('res_id', '=', self.id)],
            'context': {
                'default_res_model': self._name,
                'default_res_id': self.id,
            },
        }

    def action_view_appointments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Appointments — %s', self.name),
            'res_model': 'pashumitra.appointment',
            'view_mode': 'list,form',
            'domain': [('pet_id', '=', self.id)],
            'context': {
                'default_pet_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }

    def action_book_appointment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Book Appointment — %s', self.name),
            'res_model': 'pashumitra.appointment',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_pet_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }
