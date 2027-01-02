from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PashumitraRoom(models.Model):
    _name = 'pashumitra.room'
    _description = 'Clinic Room / Bay'
    _order = 'room_type, code, id'

    name = fields.Char(string='Room Name', required=True)
    code = fields.Char(string='Room Code', required=True, index=True)
    active = fields.Boolean(default=True)
    room_type = fields.Selection(
        selection=[
            ('consultation', 'Consultation Room'),
            ('grooming', 'Grooming Bay'),
        ],
        string='Room Type',
        required=True,
        default='consultation',
        index=True,
    )
    enforce_exclusive_room = fields.Boolean(
        string='Exclusive Room Booking',
        default=True,
        help='Indicates single-booking exclusivity for Stage 2 scheduling rules.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )

    _code_not_blank = models.Constraint(
        "check(btrim(code) <> '')",
        'Room code cannot be empty.',
    )
    _code_unique_idx = models.UniqueIndex(
        '(lower(code), company_id)',
        'Room code must be unique per company.',
    )

    def _normalize_code(self, value):
        if not isinstance(value, str):
            raise ValidationError(self.env._('Room code cannot be empty.'))
        normalized = value.strip().upper()
        if not normalized:
            raise ValidationError(self.env._('Room code cannot be empty.'))
        return normalized

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            row = dict(vals)
            row['code'] = self._normalize_code(row.get('code'))
            prepared.append(row)
        return super().create(prepared)

    def write(self, vals):
        if 'code' in vals:
            vals = dict(vals, code=self._normalize_code(vals['code']))
        return super().write(vals)
