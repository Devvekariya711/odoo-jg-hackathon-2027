"""Run with docker compose exec -T odoo python3. Both connections always roll back."""
import os

import psycopg2
from psycopg2.errors import LockNotAvailable


def connection():
    return psycopg2.connect(host=os.environ['HOST'], port=os.environ['PORT'], user=os.environ['USER'],
                            password=os.environ['PASSWORD'], dbname='clinic_final')


one, two = connection(), connection()
try:
    first, second = one.cursor(), two.cursor()
    first.execute("SELECT id FROM res_company WHERE name='PashuMitra Ahmedabad Demo'")
    company, = first.fetchone()
    first.execute("SELECT id FROM pashumitra_pet WHERE company_id=%s AND species='dog' ORDER BY id LIMIT 2", (company,))
    pets = [r[0] for r in first]
    first.execute("SELECT id FROM pashumitra_staff WHERE company_id=%s AND role='vet' ORDER BY id LIMIT 2", (company,))
    vets = [r[0] for r in first]
    first.execute("SELECT id FROM pashumitra_room WHERE company_id=%s AND room_type='consultation' ORDER BY id LIMIT 2",
                  (company,))
    rooms = [r[0] for r in first]
    first.execute("SELECT id FROM pashumitra_kennel WHERE species='dog' ORDER BY id LIMIT 2")
    kennels = [r[0] for r in first]
    for resource in ('pet', 'staff', 'room', 'kennel', 'boarding pet'):
        def attempt(cursor, index):
            pet = pets[0 if resource in ('pet', 'boarding pet') else index]
            if resource in ('kennel', 'boarding pet'):
                cursor.execute("""INSERT INTO pashumitra_stay
                    (company_id, pet_id, kennel_id, arrival, departure, state)
                    VALUES (%s,%s,%s,'2040-03-02','2040-03-05','reserved')""",
                               (company, pet, kennels[0 if resource == 'kennel' else index]))
            else:
                room = rooms[0 if resource == 'room' else index]
                cursor.execute("""INSERT INTO pashumitra_appointment
                    (company_id,name,pet_id,staff_id,room_id,exclusive_room_id,appointment_date,
                     duration_minutes,service_type,state)
                    VALUES (%s,%s,%s,%s,%s,%s,'2040-03-02 05:00:00',20,'consultation','confirmed')""",
                               (company, f'contention-{index}', pet, vets[0 if resource == 'staff' else index],
                                room, room))
            assert cursor.rowcount == 1

        attempt(first, 0)
        second.execute("SET LOCAL lock_timeout='500ms'")
        try:
            attempt(second, 1)
        except LockNotAvailable as exc:
            assert 'exclusion constraint' in exc.diag.context
        else:
            raise AssertionError(f'{resource} was double-booked')
        one.rollback()
        two.rollback()
        attempt(second, 1)
        two.rollback()
        print(resource, 'blocked and released')
finally:
    one.close()
    two.close()
