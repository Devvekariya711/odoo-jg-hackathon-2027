from psycopg2.errors import ExclusionViolation
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestBoarding(TransactionCase):
    @mute_logger('odoo.sql_db')
    def test_stay(self):
        ref = lambda key: self.env.ref('pashumitra_clinic.' + key).id
        model = self.env['pashumitra.stay']
        vals = dict(pet_id=ref('demo_pet_rocky'), arrival='2027-03-04',
                    departure='2027-03-07', kennel_id=ref('dog1'))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            model.create(dict(vals, kennel_id=ref('cat1')))
        stay = model.create(vals)
        self.assertEqual(len(stay.available_ids), 8)
        self.assertEqual(stay.half, 1350)
        for change in [dict(kennel_id=ref('dog2')), dict(pet_id=ref('demo_pet_bruno'))]:
            with self.assertRaises(ExclusionViolation), self.env.cr.savepoint():
                model.create(dict(vals, **change))
        later = model.create(dict(vals, arrival='2027-03-07', departure='2027-03-08'))
        later.action_cancel()
        stay.action_in()
        self.assertEqual(len(stay.care_ids), 3)
        stay.care_ids[0].breakfast = True
        stay.action_out()
        with self.assertRaises(ValidationError):
            stay.action_in()
