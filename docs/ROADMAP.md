# PashuMitra handoff

- [x] Stage 1 at 2cc6a6b. Owners, pets, staff, rooms and appointment workflow.
- [x] Stage 2 scheduling and owner portal.
- [x] Medical records and vaccination
- [x] Boarding
- [x] Billing and inventory
- [x] Dashboard and demo walkthrough
- [ ] Record and submit the demo video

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

Stage 6 · [Demo flow](DEMO.md) and manager dashboard. The end-to-end test covers enquiry, pet, confirmed appointment, vet history, boarding, posted invoice and reporting. The portal test checks the certificate response and boarding updates. Independent transactions confirmed that an overlapping kennel booking waits on the database constraint and can proceed after rollback.

For a new disposable demo database, choose an unused database name. The validation run used the command below. The first attempt exposed a menu ordering problem. After correcting the manifest, the module installed on the initialized prerequisites and all 17 tests passed.

```sh
docker compose exec -T odoo sh -ec 'exec odoo --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -d clinic_final --http-port=8076 --stop-after-init --with-demo -i pashumitra_clinic --test-tags=/pashumitra_clinic --log-level=test'
```

The dashboard shows zero activity until actual invoices or reservations exist. Do not use the US demo company as an Indian accounting reference. Verify GST, journals, stock and email routing in an isolated Indian company before deployment.

[Dashboard screenshot](dashboard.png) from the empty clinic ledger after restart. The upgrade run also passed 17/17 tests.
