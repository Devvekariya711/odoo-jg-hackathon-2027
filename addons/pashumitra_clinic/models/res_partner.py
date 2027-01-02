from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    is_pet_owner = fields.Boolean(
        string='Pet Owner',
        default=False,
        index=True,
        help='Indicates that this contact is registered as a pet parent at PashuMitra.',
    )
    owner_stage = fields.Selection(
        selection=[
            ('enquiry', 'Enquiry'),
            ('active', 'Active'),
        ],
        string='Owner Stage',
        default='active',
    )
    lead_source = fields.Selection(
        selection=[
            ('call', 'Phone Call'),
            ('walkin', 'Walk-in'),
            ('whatsapp', 'WhatsApp (Manual)'),
            ('referral', 'Referral'),
            ('website', 'Website'),
        ],
        string='Lead Source',
        help='Channel through which the pet parent first contacted the clinic.',
    )
    pet_ids = fields.One2many(
        comodel_name='pashumitra.pet',
        inverse_name='owner_id',
        string='Pets',
        groups='pashumitra_clinic.group_pashumitra_user',
    )
    pet_count = fields.Integer(
        string='Pets Count',
        compute='_compute_pet_count',
        groups='pashumitra_clinic.group_pashumitra_user',
    )
    ref_company_ids = fields.One2many(
        comodel_name='res.company',
        inverse_name='partner_id',
        string='Companies that refers to partner',
        bypass_search_access=True,
        readonly=True,
    )
    emergency_contact_name = fields.Char(string='Emergency Contact Name')
    emergency_contact_phone = fields.Char(string='Emergency Contact Phone')

    @api.depends('pet_ids')
    def _compute_pet_count(self):
        if not self.env['pashumitra.pet'].has_access('read'):
            for partner in self:
                partner.pet_count = 0
            return
        real_ids = [partner_id for partner_id in self.ids if isinstance(partner_id, int)]
        counts = {}
        if real_ids:
            grouped = self.env['pashumitra.pet']._read_group(
                domain=[('owner_id', 'in', real_ids)],
                groupby=['owner_id'],
                aggregates=['__count'],
            )
            counts = {owner.id: count for owner, count in grouped}
        for partner in self:
            partner.pet_count = counts.get(partner.id, 0)

    def action_view_pets(self):
        self.ensure_one()
        context = {'default_owner_id': self.id}
        if self.company_id:
            context['default_company_id'] = self.company_id.id
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Pets of %s', self.name),
            'res_model': 'pashumitra.pet',
            'view_mode': 'list,kanban,form',
            'domain': [('owner_id', '=', self.id)],
            'context': context,
        }
