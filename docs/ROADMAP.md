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

## Final verification (2027-01-02 · base `b59677b`)

Fresh disposable database `clinic_final` on `odoo:20.0` + `postgres:17` (`docker compose up -d`, verified `git status --short` clean):

- **Install & automated tests**: PASS — `0 failed, 0 error(s) of 24 tests when loading database 'clinic_final'` (`pashumitra_clinic: 36 tests 13.29s 5478 queries`, `web: 6 tests 0.03s 14 queries`), zero `pashumitra` warnings/errors, followed by `docker compose restart odoo`.
  ```sh
  docker compose exec -T odoo sh -ec 'exec odoo --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -d clinic_final --http-port=8076 --stop-after-init --with-demo -i pashumitra_clinic --test-tags=/pashumitra_clinic --log-level=test'
  ```
- **Indian demo company (`scripts/india_demo.py`)**: PASS — `COMPANY 7 PashuMitra Ahmedabad Demo in INR`, demo sales tax `5% GST S` (`2.5% SGST S`, `2.5% CGST S`), warehouse `Ahmedabad Clinic`. Mail scheduler cron deactivated (`ir_mail_server=0`).
- **GST split, partial payment & stock (`scripts/verify_india.py`, rolled back)**: PASS — ₹2,700 untaxed boarding invoice split into `2.5% SGST S` ₹67.50 and `2.5% CGST S` ₹67.50 (total ₹2,835); UPI partial payment ₹1,417.50 (`paid`, balance ₹1,417.50, `partial`) and Card balance payment ₹1,417.50 (`reconciled`, balance ₹0.00, `paid`); pharmacy stock moved `8.0 → 6.0` (`2.0` dispatched, value `-120.0`); category labels rendered on invoice HTML.
- **Reminder cron idempotency (`scripts/check_reminders.py`)**: PASS — `clinic_reminders` (`1 hours`, `failure_count=0`) and `booster_cron` (`1 days`, `failure_count=0`) each ran twice with exactly `2` queued outgoing mails (`PashuMitra appointment reminder`, `PashuMitra vaccination reminder`) and no duplicates or outbound sends.
- **Synthetic Ahmedabad demo seed (`scripts/seed_clinic.py`)**: PASS — `8` owners, `9` pets, `4` active stays, `14` clinic invoices. Dashboard totals as of `2027-01-02`: day `₹15,393.00`, week `₹29,973.00`, month `₹29,193.00`, outstanding `₹7,560.00`, kennels `2/8 dogs · 2/4 cats`, lifetime enquiry conversion `4 / 8 · 50%`. *(Week-to-date `2026-12-28`–`2027-01-02` exceeds month-to-date `2027-01-01`–`2027-01-02` by ₹780 because the seeded invoice dated `today - 3 days` / `2026-12-30` falls in the current ISO week.)*
- **Concurrency exclusion checks (`scripts/verify_contention.py`, rolled back)**: PASS — `pet`, `staff`, `room`, `kennel`, and `boarding pet` overlapping inserts each blocked on database exclusion constraints (`LockNotAvailable`) and succeeded after rollback.
- **Responsive browser checks (`scripts/browser_check.py`)**: PASS — zero browser exceptions, console errors, or HTTP 5xx; `overflow 0` on `owner-mobile` (health card + Rabies booster visibility, keyboard tab navigation, booking & rescheduling `2027-01-14` `09:00` → `09:20`), `dashboard`, `dashboard-mobile`, `stays`, `stays-form`, `bills`, `bills-form`, `usage_action`, `care`, `clinical`, and `payment`. Run with temporary synthetic Kavya Patel portal and Clinic Manager logins (`tz='Asia/Kolkata'`), deactivated after verification; Chrome launched via `/usr/bin/google-chrome` wrapper without modifying repo files.

### Known limitations & demo notes

- **No outbound email delivery**: `ir_mail_server=0` and `mail.ir_cron_mail_scheduler_action` is disabled. In `clinic_final`, `mail_mail` held `2` queued outgoing reminders and `3` `exception` rows (`111 Connection refused`: 1 install-time demo reminder and 2 password-change notices for the temporary verification logins). SMTP/external delivery is not configured or tested.
- **Demo-only GST & HSN/SAC**: `5% GST S` (`2.5% SGST` + `2.5% CGST`) is a localization test tax only. Real clinic rates and 4/6/8-digit HSN/SAC codes require accounting validation; Odoo's `l10n_in` advisory banner appears on demo invoices without HSN/SAC codes.
- **Manual operational controls**: Payment channel labels (`UPI`, `Card`, etc.) do not call external payment gateways; matching journals must be selected manually. Included package visits/shots require manual staff tracking (Annual Wellness applies a pharmacy discount at posting).
- **Environment & cosmetic notes**: Set the operator's Odoo timezone to `Asia/Kolkata` before recording (default `admin` is `Europe/Brussels`). `scripts/browser_check.py` specifies `/usr/bin/chromium`; environments with only `/usr/bin/google-chrome` need a symlink or launcher override. On the boarding stay form, the `Medication gi...` column header truncates slightly (non-blocking).
- **Submission status**: Demo video recording, upload, public link verification, and hackathon dashboard submission remain pending (deadline `2027-01-02 17:30 IST`).
