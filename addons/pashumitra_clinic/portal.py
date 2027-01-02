from datetime import date, timedelta

from psycopg2 import IntegrityError
from werkzeug.exceptions import BadRequest, NotFound

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request


class ClinicPortal(http.Controller):
    @http.route('/my/clinic', type='http', auth='user', methods=['GET', 'POST'])
    def clinic(self, pet='', service='consultation', day='', move='', slot='', **kw):
        env = request.env
        now = fields.Datetime.now()
        today = (now + timedelta(hours=5, minutes=30)).date()
        try:
            day = date.fromisoformat(day) if day else today
            if not today <= day <= today + timedelta(days=365):
                raise ValueError
        except ValueError:
            raise BadRequest() from None
        # Portal users have no general clinic permissions. Scope every elevated
        # lookup to the signed-in contact and company before resolving form IDs.
        pets = env['pashumitra.pet'].sudo().search([
            ('owner_id', '=', env.user.partner_id.id), ('company_id', '=', env.company.id)])
        model = env['pashumitra.appointment'].sudo()
        visits = model.search([('pet_id', 'in', pets.ids), ('state', '=', 'confirmed'),
                               ('emergency', '=', False), ('appointment_date', '>', now)])
        moving = visits.filtered(lambda v: str(v.id) == move)
        if move and not moving:
            raise NotFound()
        if moving:
            selected, service = moving.pet_id, moving.service_type
        else:
            selected = pets.filtered(lambda p: str(p.id) == pet) if pet else pets[:1]
            if service not in ('consultation', 'grooming') or (pet and not selected):
                raise BadRequest()
        slots = model._free_slots(selected, service, day, moving) if selected else {}
        error = False
        if request.httprequest.method == 'POST':
            if slot in slots:
                try:
                    with env.cr.savepoint():
                        if moving:
                            moving.write(slots[slot])
                        else:
                            model.create(dict(slots[slot], pet_id=selected.id, service_type=service,
                                              company_id=env.company.id)).action_confirm()
                    return request.redirect('/my/clinic')
                except (IntegrityError, UserError):
                    pass
            error = True
        photos = env['pashumitra.care'].sudo().search([
            ('company_id', '=', env.company.id), ('pet_id', 'in', pets.ids),
            ('photo', '!=', False)], order='day desc', limit=12)
        return request.render('pashumitra_clinic.booking', dict(
            photos=photos, pets=pets, visits=visits, selected=selected, moving=moving, service=service,
            day=day.isoformat(), slots=slots, error=error, ist=timedelta(hours=5, minutes=30)))

    @http.route('/my/clinic/certificate/<int:shot_id>', type='http', auth='user', methods=['GET'])
    def certificate(self, shot_id):
        env = request.env
        shot = env['pashumitra.vaccine'].sudo().search([
            ('id', '=', shot_id), ('pet_id.owner_id', '=', env.user.partner_id.id),
            ('company_id', '=', env.company.id)])
        if not shot or not shot.certificate:
            raise NotFound()
        return request.make_response(shot.certificate.content, headers=[
            ('Content-Type', 'application/octet-stream'), ('Cache-Control', 'private, no-store'),
            ('Content-Disposition', 'attachment; filename="vaccination-certificate"')])
