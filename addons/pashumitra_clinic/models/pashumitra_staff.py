from odoo import fields, models


class PashumitraStaff(models.Model):
    _name = 'pashumitra.staff'
    _description = 'Clinic Staff'
    _order = 'role, name, id'

    name = fields.Char(string='Name', required=True, index=True)
    active = fields.Boolean(default=True)
    role = fields.Selection(
        selection=[
            ('vet', 'Veterinarian'),
            ('groomer', 'Groomer'),
            ('assistant', 'Assistant'),
            ('reception', 'Reception'),
            ('caretaker', 'Caretaker'),
        ],
        string='Role',
        required=True,
        default='vet',
        index=True,
    )
    is_senior = fields.Boolean(
        string='Senior Staff',
        default=False,
        help='Marks senior staff (used in Stage 2 for anxious/reactive pet grooming assignment).',
    )
    specialization = fields.Char(string='Specialization')
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    user_id = fields.Many2one(comodel_name='res.users', string='Related User', ondelete='set null')
    partner_id = fields.Many2one(comodel_name='res.partner', string='Contact', ondelete='set null')
    is_available = fields.Boolean(
        string='Available',
        default=True,
        help='Availability flag prepared for Stage 2 leave and conflict handling.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    leave_start = fields.Datetime(string='Unavailable from')
    leave_end = fields.Datetime(string='Unavailable until')
    _leave_period = models.Constraint(
        'CHECK ((leave_start IS NULL AND leave_end IS NULL) OR '
        '(leave_start IS NOT NULL AND leave_end IS NOT NULL AND leave_start < leave_end))',
        'Enter both leave dates with the end after the start.',
    )
