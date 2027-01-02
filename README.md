# Odoo × JG University Hackathon 2027 — PashuMitra Pet Clinic

**Virtual round** · Odoo `20.0` (`20.0-20261223`) + PostgreSQL `17` custom addon for **PashuMitra Pet Care** (Ahmedabad).

[Contribution checklist](#contribution-checklist) · [Issues](https://github.com/Devvekariya711/odoo-jg-hackathon-2027/issues) · [Releases](https://github.com/Devvekariya711/odoo-jg-hackathon-2027/releases) · [Commit history](https://github.com/Devvekariya711/odoo-jg-hackathon-2027/commits/main/)

## Current prototype

[Demo walkthrough](docs/DEMO.md) · [Verification log](docs/ROADMAP.md)

The module depends on Contacts, Mail, Portal, Invoicing, Inventory, product expiry and Indian localization. It includes owner and pet records, confirmed-slot protection, portal booking, health cards, vaccine due lists, boarding, native invoices, inventory movements and a manager dashboard. The walkthrough is ready for recording. No video or submission has been sent.

### Configuration and limits

- Set the clinic time zone to Asia/Kolkata. Draft appointments do not reserve slots. Use the leave interval for a planned absence and review existing bookings when availability changes.
- Use the exact owner contact for portal access. The portal at `/my/clinic` shows upcoming visits, health records and recent boarding photos. The reminder jobs queue mail for owners with email addresses. Configure and test delivery separately.
- Enter visits and vaccinations on the pet form. Mark an old booster complete when recording the next dose. Clinical visit rows require vet or manager access. Reception can see upcoming and overdue vaccinations.
- Boarding uses checkout-exclusive dates. Check-in generates one checklist per night. Open the same invoice to register a partial payment and later clear the balance. Record the channel on each payment and select the matching journal. Payment labels do not initiate external transactions.
- Configure the Indian company, currency, GST and exempt taxes before use. Set consultation and vaccination prices. Verify the product prices in INR. The package products describe their benefits. Annual Wellness applies a pharmacy discount at posting. Staff must verify included visits, shots and other package usage manually.
- For direct clinic invoices, select a pet and classify every product on its Clinic tab. Posting dispatches pharmacy and food from the first warehouse for that company. Keep the sale independent of other delivery orders. Use credit notes and separate inventory returns for corrections. Daily manager activities cover low quantities and batches expiring within 14 days.
- Managers need accounting access for reporting and inventory access for dispensing. The dashboard shows INR posted sales net of tax and credit notes, current open invoices, booked kennels on the selected date, and lifetime conversion of enquiry contacts to fully paid invoices. Shared contacts can appear across companies. Cash flow and tax returns belong in Accounting.

## Stage 1 Scope (`addons/pashumitra_clinic`)

- **`res.partner` extension**: `is_pet_owner`, `owner_stage` (`enquiry`/`active`), `lead_source` (`call`/`walkin`/`whatsapp`/`referral`/`website`), `pet_ids`, `pet_count` (restricted to `group_pashumitra_user` in views/fields so non-clinic users keep using Contacts normally), `ref_company_ids` (used by `ir.access` to prevent reception from editing/archiving company or internal-user partners), `emergency_contact_name`, `emergency_contact_phone`, and `Pets` smart button / notebook tab.
- **`pashumitra.pet`**: Pet profiles (`image.mixin`, `mail.thread`, `mail.activity.mixin`), sequence code (`PET/00001`, immutable for non-superuser edits), linked `owner_id` (auto-flags `owner.is_pet_owner`, `ondelete='restrict'`, `check_company=True`), stored `owner_name` & `owner_phone`, `species`, `breed`, `gender`, `is_neutered`, `date_of_birth` & computed `age_display`, finite `weight_kg` (`0..500`, SQL `>= 0`), optional case-insensitive unique `microchip_no` (uppercased, partial `UniqueIndex`), `temperament`, `allergies`, `medical_notes`, `feeding_notes`, `ir.attachment` certificate smart button, fast search (`name`, `code`, `owner_name`, `owner_phone`, `microchip_no`, `breed`, `allergies`, plus `temperament` facet), and `Book Appointment` action passing `default_company_id`.
- **`pashumitra.staff`**: Clinic staff (`vet`, `groomer`, `assistant`, `reception`, `caretaker`), `is_senior`, `specialization`, `is_available`.
- **`pashumitra.room`**: Rooms/bays (`consultation`, `grooming`), normalized non-blank case-insensitive unique `code` per company (`UniqueIndex`), `enforce_exclusive_room`.
- **`pashumitra.appointment`**: Persisted bookings (`APT/00001`, immutable for non-superuser edits), `pet_id`/`staff_id`/`room_id` (`check_company=True` + linked read-access check), derived stored `owner_id` (rejects manual desync), `service_type` (`consultation`/`vaccination`/`grooming`/`checkup`), `appointment_date` (year `< 9999`), `duration_minutes` (default 20 vet / 60 grooming via `default_get` & `service_type` changes, integer `1..1440`), computed `end_datetime`, enforced workflow (`draft → confirmed → done`, `draft/confirmed → cancelled → draft`; booking fields locked on `done`, `notes` remain editable for post-visit remarks), and chatter.

### Explicit Out-of-Scope
- WhatsApp API/bot integration (manual source tag only; reminders use Odoo mail/activities).
- Extra animations or unrelated standalone frontend.
- Fake/mock dashboard data.


## Odoo 20.0 Compatibility Notes
- Security uses `security/ir.access.csv` (loaded **last** in `__manifest__.py`) with raw dotted model names, split `res.partner` `c` + scoped `u` rules, and global multi-company restrictions (replaces legacy `ir.model.access.csv` and `ir.rule`).
- Groups use `res.groups.privilege` + `privilege_id` and `group_ids`/`user_ids`.
- Database integrity uses `models.Constraint` and `models.UniqueIndex` (no `_sql_constraints`).
- Views use `<list>`, `<kanban>` with `<t t-name="card">`, plain `<group>` in `<search>`, `<chatter/>`, and verified Material Symbols icons (no `attrs`/`states`/`<tree>`).
- `res.partner` omits removed `mobile`/`company_type` fields and does not write `is_company`.
- `--with-demo` is required on DB init in Odoo 20.0 to load demo data.

## Local Setup & Verification (Docker Compose)

1. Optional: copy `.env.example` to `.env` for local overrides (`.env` is gitignored; do not commit credentials).
2. Validate compose config and start services:
   ```bash
   docker compose config
   docker compose up -d
   ```
3. Initialize database `pashumitra` with demo data and install `pashumitra_clinic`:
   ```bash
   docker compose exec -T odoo odoo \
     --db_host=db --db_port=5432 --db_user=odoo --db_password=odoo_local_dev \
     -d pashumitra -i pashumitra_clinic --with-demo --stop-after-init
   ```
4. Run the module tests (using alternate `--http-port=8070` so the running server on `8069` does not conflict):
   ```bash
   docker compose exec -T odoo odoo \
     --db_host=db --db_port=5432 --db_user=odoo --db_password=odoo_local_dev \
     --http-port=8070 -d pashumitra -u pashumitra_clinic --test-tags=/pashumitra_clinic \
     --log-level=test --stop-after-init
   ```
5. Restart with `docker compose restart odoo` after a module upgrade. Open `http://localhost:8069/web/login?db=pashumitra`, log in to `pashumitra`, and open **PashuMitra** → **Owners / Pets / Appointments / Configuration (Staff, Rooms & Bays)**.

## Contribution checklist

1. Confirm the round’s rules before sharing materials publicly. Keep private judging links and credentials out of the repository.
2. Describe the user action your change supports and the result a reviewer should see.
3. For this hackathon round, completed stages are pushed directly to `main` (instead of separate PRs) with the exact verification commands and results recorded in the commit description. Include screenshots for UI changes when available.
4. Update docs/ROADMAP.md with the verification results.
