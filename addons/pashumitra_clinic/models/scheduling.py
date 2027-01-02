from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


def exclusion(column):
    # A singleton range gives integer IDs native GiST support without btree_gist.
    return models.Constraint(
        f"""EXCLUDE USING gist (
            int8range({column}, {column}, '[]') WITH &&,
            tsrange(appointment_date, appointment_date + duration_minutes * interval '1 minute', '[)') WITH &&
        ) WHERE (state IN ('confirmed', 'done') AND {column} IS NOT NULL)""",
        'This time overlaps another booking. Choose another slot.',
    )


class Appointment(models.Model):
    _inherit = 'pashumitra.appointment'

    emergency = fields.Boolean(string='Emergency walk-in', tracking=True, copy=False)
    exclusive_room_id = fields.Many2one('pashumitra.room', compute='_compute_exclusive_room', store=True)
    _pet_slot = exclusion('pet_id')
    _staff_slot = exclusion('staff_id')
    _room_slot = exclusion('exclusive_room_id')

    @api.depends('room_id.enforce_exclusive_room', 'room_id.room_type')
    def _compute_exclusive_room(self):
        for visit in self:
            room = visit.room_id
            visit.exclusive_room_id = room if room.enforce_exclusive_room or room.room_type == 'grooming' else False

    @api.constrains('appointment_date', 'duration_minutes', 'state', 'staff_id',
                    'pet_id', 'room_id', 'service_type', 'emergency')
    def _check_schedule(self):
        for visit in self:
            if visit.state == 'cancelled':
                continue
            start = visit.appointment_date
            end = start + timedelta(minutes=visit.duration_minutes)
            opening = start.replace(hour=3, minute=30, second=0, microsecond=0)
            if start < opening or end > opening + timedelta(hours=11):
                raise ValidationError(self.env._('Book within 09:00–20:00 Ahmedabad time.'))
            if visit.state == 'draft':
                continue
            staff, room, pet = visit.staff_id, visit.room_id, visit.pet_id
            grooming = visit.service_type == 'grooming'
            if visit.duration_minutes != visit._default_duration_for_service(visit.service_type):
                raise ValidationError(self.env._('Use 60 minutes for grooming and 20 for clinical visits.'))
            if not staff.active or staff.role != ('groomer' if grooming else 'vet'):
                raise ValidationError(self.env._('Assign an active groomer for grooming or a veterinarian for clinical visits.'))
            if not room.active or room.room_type != ('grooming' if grooming else 'consultation'):
                raise ValidationError(self.env._('Select the correct consultation room or grooming bay.'))
            if visit.emergency and grooming:
                raise ValidationError(self.env._('Emergency walk-ins need veterinary care.'))
            if grooming and pet.species == 'dog' and pet.temperament in ('reactive', 'anxious') and not staff.is_senior:
                raise ValidationError(self.env._('This dog needs a senior groomer.'))
            if not staff.is_available or (staff.leave_start and staff.leave_start < end and staff.leave_end > start):
                raise ValidationError(self.env._('Staff member unavailable at this time.'))

    reminder_for = fields.Datetime(copy=False, readonly=True)
    reminder_mail_id = fields.Many2one('mail.mail', copy=False, readonly=True, groups='base.group_system')

    def write(self, vals):
        if not self.env.su and {'reminder_mail_id', 'reminder_for'} & vals.keys():
            raise ValidationError(self.env._('Reminder status is managed by the scheduler.'))
        if not set(('state', 'appointment_date', 'pet_id')).intersection(vals):
            return super().write(vals)
        before = {row.id: tuple(row[key] for key in ('state', 'appointment_date', 'pet_id')) for row in self}
        result = super().write(vals)
        changed = self.filtered(lambda row: before[row.id] != tuple(row[key] for key in ('state', 'appointment_date', 'pet_id')))
        if changed:
            changed.sudo().reminder_mail_id.filtered(lambda mail: mail.state == 'outgoing').write({'state': 'cancel'})
            changed.sudo().write({'reminder_mail_id': False, 'reminder_for': False})
        return result


    @api.model
    def _queue_reminders(self):
        tomorrow = (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date() + timedelta(days=1)
        start = fields.Datetime.to_datetime(tomorrow) - timedelta(hours=5, minutes=30)
        for visit in self.search([('state', '=', 'confirmed'), ('appointment_date', '>=', start),
                                  ('appointment_date', '<', start + timedelta(days=1))]):
            if visit.reminder_for == visit.appointment_date or not visit.owner_id.email:
                continue
            local = visit.appointment_date + timedelta(hours=5, minutes=30)
            message = self.env['mail.mail'].create({
                'subject': self.env._('PashuMitra appointment reminder'),
                'email_to': visit.owner_id.email,
                'body_html': self.env._('Your clinic visit is scheduled for %s IST.', local.strftime('%d %b %Y %H:%M')),
            })
            visit.sudo().write({'reminder_for': visit.appointment_date, 'reminder_mail_id': message.id})

    @api.model
    def _free_slots(self, pet, service, day, moving):
        """Return the first suitable team for each available start, in IST."""
        grooming = service == 'grooming'
        staff = self.env['pashumitra.staff'].search([
            ('company_id', '=', pet.company_id.id), ('is_available', '=', True),
            ('role', '=', 'groomer' if grooming else 'vet')])
        if grooming and pet.species == 'dog' and pet.temperament in ('anxious', 'reactive'):
            staff = staff.filtered('is_senior')
        rooms = self.env['pashumitra.room'].search([
            ('company_id', '=', pet.company_id.id),
            ('room_type', '=', 'grooming' if grooming else 'consultation')])
        opening = fields.Datetime.to_datetime(day) + timedelta(hours=3, minutes=30)
        closing = opening + timedelta(hours=11)
        visits = self.search([('company_id', '=', pet.company_id.id),
                              ('state', 'in', ['confirmed', 'done']),
                              ('appointment_date', '<', closing), ('end_datetime', '>', opening)]) - moving
        duration = self._default_duration_for_service(service)
        slots = {}
        now = fields.Datetime.now()
        for offset in range(0, 661 - duration, 20):
            start = opening + timedelta(minutes=offset)
            end = start + timedelta(minutes=duration)
            if start <= now:
                continue
            busy = visits.filtered(lambda v: v.appointment_date < end and v.end_datetime > start)
            if pet in busy.pet_id:
                continue
            team = (staff - busy.staff_id).filtered(
                lambda s: not s.leave_start or s.leave_start >= end or s.leave_end <= start)
            available = rooms - busy.exclusive_room_id
            if team and available:
                label = (start + timedelta(hours=5, minutes=30)).strftime('%H:%M')
                slots[label] = dict(appointment_date=start, staff_id=team[0].id, room_id=available[0].id)
        return slots
