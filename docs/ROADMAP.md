# PashuMitra handoff

- [x] Stage 1 at 2cc6a6b. Owners, pets, staff, rooms and appointment workflow.
- [x] Stage 2 scheduling and owner portal.
- [x] Medical records and vaccination
- [x] Boarding
- [x] Billing and inventory
- [ ] Dashboard and demo

## Verify scheduling

From the repository root with the README demo database initialized, run

```sh
docker compose up -d
docker compose exec -T odoo sh -ec 'exec odoo --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -d pashumitra --http-port=8070 --stop-after-init -u pashumitra_clinic --test-tags=/pashumitra_clinic --log-level=test'
docker compose restart odoo
```

Set staff user time zones to Asia/Kolkata. Staff forms use Odoo user time zones. The portal always displays IST. Drafts reserve nothing. Confirm a visit to reserve resources. For emergencies, mark Emergency walk-in and choose a free veterinarian and consultation room. Move conflicting visits first. Record one leave interval per staff member or clear Available for sickness. Review existing bookings manually when availability changes.

Grant portal access to the exact pet owner contact. Open My Account → Manage pet appointments (/my/clinic). Choose a pet, service and day, then find times and select a time to confirm. Reschedule from the upcoming visits list. Slots start every 20 minutes within the next year. The hourly reminder job queues tomorrow's visits for owners with email. Configure outbound mail separately and keep demo mail isolated.

Stage 2 review checkpoint on base 2cc6a6b. Live upgrade passed 12/12. Fresh demo install passed 14/14. A second PostgreSQL session blocked on a conflicting pet booking and succeeded after rollback. The Stage 1 workflow fixture now moves grooming to the consultation end before confirmation. Portal HTTP tests covered booking, moving and rejecting another owner's pet. Mail queue creation tested, external delivery unverified.

Stage 3 · Clinical history, vaccine alerts and owner health cards. 13 tests passed on upgrade.

Stage 4 · Species-specific kennel reservations and daily care. 14 tests passed including date edges, kennel and pet conflicts.

Stage 5 · Clinic invoicing, split payments, inventory movements and batch alerts. 15 tests passed including a partial UPI payment, invoice reuse, stock and discount checks.
