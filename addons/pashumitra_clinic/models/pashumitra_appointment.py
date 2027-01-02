from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class PashumitraAppointment(models.Model):
    _name = 'pashumitra.appointment'
    _description = 'Clinic Appointment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'appointment_date desc, id desc'

    ALLOWED_TRANSITIONS = {
        'draft': {'confirmed', 'cancelled'},
        'confirmed': {'done', 'cancelled'},
        'cancelled': {'draft'},
        'done': set(),
    }
    _LOCKED_ON_DONE_FIELDS = {
        'pet_id',
        'service_type',
        'staff_id',
        'room_id',
        'appointment_date',
        'duration_minutes',
        'company_id',
        'reason',
        'name',
    }

    name = fields.Char(
        string='Reference',
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: self.env._('New'),
        index=True,
    )
    pet_id = fields.Many2one(
        comodel_name='pashumitra.pet',
        string='Pet',
        required=True,
        ondelete='restrict',
        check_company=True,
        tracking=True,
        index=True,
    )
    owner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Owner',
        related='pet_id.owner_id',
        store=True,
        readonly=True,
        index=True,
    )
    owner_phone = fields.Char(
        string='Owner Phone',
        related='pet_id.owner_id.phone',
        readonly=True,
    )
    service_type = fields.Selection(
        selection=[
            ('consultation', 'Consultation'),
            ('vaccination', 'Vaccination'),
            ('grooming', 'Grooming'),
            ('checkup', 'Check-up'),
        ],
        string='Service Type',
        required=True,
        default='consultation',
        tracking=True,
    )
    staff_id = fields.Many2one(
        comodel_name='pashumitra.staff',
        string='Assigned Staff',
        ondelete='set null',
        check_company=True,
        tracking=True,
    )
    room_id = fields.Many2one(
        comodel_name='pashumitra.room',
        string='Room / Bay',
        ondelete='set null',
        check_company=True,
        tracking=True,
    )
    appointment_date = fields.Datetime(
        string='Appointment Date',
        required=True,
        tracking=True,
        index=True,
    )
    duration_minutes = fields.Integer(
        string='Duration (Minutes)',
        required=True,
        default=20,
        tracking=True,
    )
    end_datetime = fields.Datetime(
        string='End Time',
        compute='_compute_end_datetime',
        store=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        required=True,
        default='draft',
        tracking=True,
        index=True,
    )
    reason = fields.Char(string='Reason for Visit')
    notes = fields.Text(string='Notes')
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    _name_unique = models.Constraint(
        'unique(name)',
        'Appointment reference must be unique.',
    )
    _duration_positive = models.Constraint(
        'check(duration_minutes > 0)',
        'Appointment duration must be greater than zero.',
    )

    @staticmethod
    def _default_duration_for_service(service_type):
        return 60 if service_type == 'grooming' else 20

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        if (
            'duration_minutes' in fields_list
            and 'default_duration_minutes' not in self.env.context
        ):
            service_type = defaults.get('service_type') or self.env.context.get(
                'default_service_type', 'consultation'
            )
            defaults['duration_minutes'] = self._default_duration_for_service(service_type)
        return defaults

    @api.depends('appointment_date', 'duration_minutes')
    def _compute_end_datetime(self):
        for appointment in self:
            if (
                appointment.appointment_date
                and isinstance(appointment.duration_minutes, int)
                and 1 <= appointment.duration_minutes <= 1440
            ):
                try:
                    appointment.end_datetime = appointment.appointment_date + timedelta(
                        minutes=appointment.duration_minutes
                    )
                except OverflowError as exc:
                    raise ValidationError(
                        self.env._('Appointment date is out of supported range.')
                    ) from exc
            else:
                appointment.end_datetime = False

    @api.onchange('service_type')
    def _onchange_service_type(self):
        if self.service_type:
            self.duration_minutes = self._default_duration_for_service(self.service_type)

    def _validate_duration(self, value):
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValidationError(
                self.env._('Appointment duration must be a whole number of minutes.')
            )
        if not (1 <= value <= 1440):
            raise ValidationError(
                self.env._('Appointment duration must be between 1 and 1440 minutes.')
            )

    def _validate_appointment_date(self, value):
        if not value:
            return
        try:
            dt = fields.Datetime.to_datetime(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(self.env._('Invalid appointment date.')) from exc
        if dt and dt.year >= 9999:
            raise ValidationError(self.env._('Appointment date year must be earlier than 9999.'))

    def _check_company_target(self, company_id):
        if not self.env.su and (
            not company_id or company_id not in self.env.user.company_ids.ids
        ):
            raise AccessError(
                self.env._('You cannot assign an appointment to an unauthorized company.')
            )

    def _check_linked_read_access(self, model_name, record_id):
        if (
            not self.env.su
            and isinstance(record_id, int)
            and not isinstance(record_id, bool)
            and record_id > 0
        ):
            self.env[model_name].browse(record_id).check_access('read')

    @api.model_create_multi
    def create(self, vals_list):
        new_label = self.env._('New')
        prepared = []
        for vals in vals_list:
            row = dict(vals)
            if not row.get('pet_id'):
                raise ValidationError(self.env._('A pet must be selected for every appointment.'))
            if 'company_id' in row:
                self._check_company_target(row['company_id'])
            self._check_linked_read_access('pashumitra.pet', row['pet_id'])
            if row.get('staff_id'):
                self._check_linked_read_access('pashumitra.staff', row['staff_id'])
            if row.get('room_id'):
                self._check_linked_read_access('pashumitra.room', row['room_id'])
            if 'owner_id' in row:
                if not self.env.su:
                    raise ValidationError(
                        self.env._(
                            'Owner is derived automatically from the selected pet and cannot be set manually.'
                        )
                    )
                pet_owner_id = self.env['pashumitra.pet'].browse(row['pet_id']).owner_id.id
                if row['owner_id'] != pet_owner_id:
                    raise ValidationError(
                        self.env._('Owner must match the selected pet owner.')
                    )
            if not self.env.su and row.get('state', 'draft') != 'draft':
                raise UserError(self.env._('New appointments must start in Draft status.'))
            if 'appointment_date' in row:
                self._validate_appointment_date(row['appointment_date'])
            if 'duration_minutes' not in row:
                row['duration_minutes'] = self._default_duration_for_service(
                    row.get('service_type', 'consultation')
                )
            self._validate_duration(row['duration_minutes'])
            if not row.get('name') or row['name'] in ('New', new_label):
                row['name'] = (
                    self.env['ir.sequence'].next_by_code('pashumitra.appointment') or new_label
                )
            prepared.append(row)
        return super().create(prepared)

    def write(self, vals):
        if 'name' in vals and not self.env.su:
            raise UserError(
                self.env._('Appointment reference is sequence-managed and cannot be modified.')
            )
        if 'pet_id' in vals and not vals['pet_id']:
            raise ValidationError(self.env._('A pet must be selected for every appointment.'))
        if 'company_id' in vals:
            self._check_company_target(vals['company_id'])
        if 'pet_id' in vals and vals['pet_id']:
            self._check_linked_read_access('pashumitra.pet', vals['pet_id'])
        if 'staff_id' in vals and vals['staff_id']:
            self._check_linked_read_access('pashumitra.staff', vals['staff_id'])
        if 'room_id' in vals and vals['room_id']:
            self._check_linked_read_access('pashumitra.room', vals['room_id'])
        if 'owner_id' in vals:
            if not self.env.su:
                raise ValidationError(
                    self.env._(
                        'Owner is derived automatically from the selected pet and cannot be modified manually.'
                    )
                )
            for appointment in self:
                target_pet = (
                    self.env['pashumitra.pet'].browse(vals['pet_id'])
                    if 'pet_id' in vals
                    else appointment.pet_id
                )
                if vals['owner_id'] != target_pet.owner_id.id:
                    raise ValidationError(
                        self.env._('Owner must match the selected pet owner.')
                    )
        if 'duration_minutes' in vals:
            self._validate_duration(vals['duration_minutes'])
        if 'appointment_date' in vals:
            self._validate_appointment_date(vals['appointment_date'])

        locked_touched = self._LOCKED_ON_DONE_FIELDS.intersection(vals)
        if locked_touched:
            done_records = self.filtered(lambda apt: apt.state == 'done')
            if done_records:
                raise UserError(
                    self.env._(
                        'Completed appointments cannot modify booking fields: %s.',
                        ', '.join(sorted(locked_touched)),
                    )
                )

        if 'state' in vals:
            new_state = vals['state']
            for appointment in self:
                if new_state == appointment.state:
                    continue
                if new_state not in self.ALLOWED_TRANSITIONS.get(appointment.state, set()):
                    raise UserError(
                        self.env._(
                            'Invalid status transition from %(old)s to %(new)s.',
                            old=appointment.state,
                            new=new_state,
                        )
                    )

        if 'service_type' in vals and 'duration_minutes' not in vals:
            new_service = vals['service_type']
            changed = self.filtered(lambda apt: apt.service_type != new_service)
            unchanged = self - changed
            res = True
            if unchanged:
                res = super(PashumitraAppointment, unchanged).write(vals) and res
            if changed:
                updated_vals = dict(
                    vals,
                    duration_minutes=self._default_duration_for_service(new_service),
                )
                res = super(PashumitraAppointment, changed).write(updated_vals) and res
            return res

        return super().write(vals)

    def action_confirm(self):
        for appointment in self:
            if appointment.state != 'draft':
                raise UserError(self.env._('Only draft appointments can be confirmed.'))
        self.write({'state': 'confirmed'})

    def action_done(self):
        for appointment in self:
            if appointment.state != 'confirmed':
                raise UserError(self.env._('Only confirmed appointments can be marked done.'))
        self.write({'state': 'done'})

    def action_cancel(self):
        for appointment in self:
            if appointment.state == 'done':
                raise UserError(self.env._('Completed appointments cannot be cancelled.'))
            if appointment.state == 'cancelled':
                raise UserError(self.env._('Appointment is already cancelled.'))
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        for appointment in self:
            if appointment.state != 'cancelled':
                raise UserError(
                    self.env._('Only cancelled appointments can be reset to draft.')
                )
        self.write({'state': 'draft'})
