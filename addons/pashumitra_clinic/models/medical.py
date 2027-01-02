from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class Pet(models.Model):
    _inherit = 'pashumitra.pet'

    visit_ids = fields.One2many('pashumitra.visit', 'pet_id', groups='pashumitra_clinic.group_pashumitra_vet')
    vaccine_ids = fields.One2many('pashumitra.vaccine', 'pet_id')


class Visit(models.Model):
    _name = 'pashumitra.visit'
    _description = 'Clinical visit'
    _order = 'visit_date desc, id desc'
    _rec_name = 'diagnosis'
    _check_company_auto = True

    pet_id = fields.Many2one('pashumitra.pet', required=True, ondelete='restrict', check_company=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    appointment_id = fields.Many2one('pashumitra.appointment', check_company=True, ondelete='restrict')
    vet_id = fields.Many2one('pashumitra.staff', required=True, check_company=True, ondelete='restrict')
    visit_date = fields.Date(required=True, default=fields.Date.context_today)
    symptoms = fields.Text(required=True)
    weight_kg = fields.Float(required=True)
    diagnosis = fields.Char(required=True)
    prescription = fields.Text()
    _weight = models.Constraint('CHECK(weight_kg > 0 AND weight_kg <= 500)', 'Enter a valid weight in kg.')
    _one_visit = models.Constraint('UNIQUE(appointment_id)', 'This appointment already has a clinical record.')

    @api.constrains('vet_id', 'pet_id', 'appointment_id')
    def _check_visit(self):
        for visit in self:
            apt = visit.appointment_id
            if visit.vet_id.role != 'vet' or (apt and (
                    apt.pet_id != visit.pet_id or apt.staff_id != visit.vet_id or apt.state != 'done')):
                raise ValidationError(self.env._('Choose a vet and a completed appointment for this pet and vet.'))


class Vaccine(models.Model):
    _name = 'pashumitra.vaccine'
    _description = 'Vaccination'
    _order = 'due_date, id'
    _check_company_auto = True

    name = fields.Char(required=True, string='Vaccine')
    pet_id = fields.Many2one('pashumitra.pet', required=True, check_company=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    given = fields.Date(required=True, default=fields.Date.context_today)
    due_date = fields.Date(required=True, index=True)
    completed = fields.Boolean(string='Booster given')
    alerted_for = fields.Date(readonly=True, copy=False)
    reminder_mail_id = fields.Many2one('mail.mail', copy=False, readonly=True, groups='base.group_system')

    def write(self, vals):
        if not self.env.su and {'reminder_mail_id', 'alerted_for'} & vals.keys():
            raise ValidationError(self.env._('Reminder status is managed by the scheduler.'))
        if not set(('due_date', 'completed', 'pet_id')).intersection(vals):
            return super().write(vals)
        before = {row.id: tuple(row[key] for key in ('due_date', 'completed', 'pet_id')) for row in self}
        result = super().write(vals)
        changed = self.filtered(lambda row: before[row.id] != tuple(row[key] for key in ('due_date', 'completed', 'pet_id')))
        if changed:
            changed.sudo().reminder_mail_id.filtered(lambda mail: mail.state == 'outgoing').write({'state': 'cancel'})
            changed.sudo().write({'reminder_mail_id': False, 'alerted_for': False})
        return result

    certificate = fields.Binary(attachment=True)
    filename = fields.Char()
    _dates = models.Constraint('CHECK(due_date > given)', 'The booster must follow vaccination.')

    @api.model
    def _notify_due(self):
        today = (fields.Datetime.now() + timedelta(hours=5, minutes=30)).date()
        for shot in self.search([('completed', '=', False), ('due_date', '<=', today + timedelta(days=7))]):
            if shot.alerted_for == shot.due_date:
                continue
            owner = shot.pet_id.owner_id
            if owner.email:
                message = self.env['mail.mail'].create({
                    'subject': self.env._('PashuMitra vaccination reminder'),
                    'email_to': owner.email,
                    'body_html': self.env._('Please contact the clinic about a booster due on %s.', shot.due_date),
                })
                shot.sudo().write({'alerted_for': shot.due_date, 'reminder_mail_id': message.id})
