# PashuMitra — Pet Care & Veterinary Clinic Management System

**Odoo × JG University Hackathon 2027 · Virtual round**

A unified clinic workspace built on Odoo for pet owners, veterinarians, groomers, boarding staff and clinic managers. PashuMitra connects each pet's care journey—from an enquiry and appointment through treatment, boarding, billing and reporting—without duplicating records across separate tools.

![Odoo](https://img.shields.io/badge/Odoo-20.0-714B67?style=flat-square)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat-square)
![Module](https://img.shields.io/badge/Addon-pashumitra__clinic-00897B?style=flat-square)
![Verification](https://img.shields.io/badge/Final%20suite-24%20tests%2C%200%20failures-2E7D32?style=flat-square)

**[▶ Watch the final 3:18 submitted demo](https://drive.google.com/file/d/1XGYZjZTYHW7gmcUyHXd368MyR9EJjyaz/view?usp=sharing)** · [Demo runbook](docs/DEMO.md) · [Verification & limitations](docs/ROADMAP.md) · [Commit history](https://github.com/Devvekariya711/odoo-jg-hackathon-2027/commits/main/)

> **Virtual-round submission:** the repository and final animated demo were submitted on 2 January 2027. Q&A Round 2 is completed; evaluation and selection are pending. The video shows the working application with synthetic clinic records; no real patient information is used.

## Quick preview

<table>
  <tr>
    <td width="74%"><a href="https://drive.google.com/file/d/1XGYZjZTYHW7gmcUyHXd368MyR9EJjyaz/view?usp=sharing"><img src="docs/preview/dashboard-demo.png" alt="Actual PashuMitra manager dashboard with synthetic January 2027 clinic data" width="100%"></a></td>
    <td width="26%"><a href="https://drive.google.com/file/d/1XGYZjZTYHW7gmcUyHXd368MyR9EJjyaz/view?usp=sharing"><img src="docs/preview/owner-portal-mobile.png" alt="Actual mobile owner portal showing Chiku's health card and available appointment times" width="100%"></a></td>
  </tr>
  <tr><td><strong>Manager dashboard</strong> · live clinic totals, occupancy and invoices</td><td><strong>Mobile owner portal</strong> · health and bookings</td></tr>
</table>

**[▶ Click either screenshot to watch the full demo](https://drive.google.com/file/d/1XGYZjZTYHW7gmcUyHXd368MyR9EJjyaz/view?usp=sharing)**

*Actual application captures using synthetic demonstration data. Images open the video on Google Drive.*

## Why PashuMitra?

A pet's history, staff availability, vaccination schedule and payments need to agree across the clinic. A disconnected workflow makes it easy to lose track of booster dates, double-book a groomer, reserve an occupied kennel or overlook an unpaid balance.

PashuMitra brings these actions into one Odoo addon. Staff manage one linked record set, owners can access their own pet's care details, and managers can trace dashboard figures back to actual transactions.

## The care journey

| Step | What the working prototype supports |
| --- | --- |
| **1 · Register** | Owner enquiries, contact details, multiple pets per family, pet photos, microchips, allergies and temperament. |
| **2 · Schedule** | Service-specific booking lengths, available staff and rooms, conflict protection, senior groomer requirement for reactive dogs, owner portal booking and rescheduling. |
| **3 · Treat** | Vet visit history, diagnosis, weight, prescription, vaccinations, booster alerts, certificate attachments and owner health card. |
| **4 · Board** | Species-specific kennels, date-based occupancy checks, check-in and daily diet/medication/care tasks, boarding photo updates. |
| **5 · Bill & dispense** | Native Odoo invoices, INR and demo GST, partial and balance payments, payment channel records, package usage records, pharmacy/food stock dispatch and low-stock/expiry activities. |
| **6 · Review** | Day/week/month posted sales, open invoices, kennel occupancy, enquiry conversion, pharmacy units sold and invoice traceability. |

The portal is available at `/my/clinic` to the owner contact granted portal access.

## A look at the demo

The captured walkthrough demonstrates actual Odoo records and validation messages, including the rejected junior-groomer and overlapping-appointment bookings, a pet's clinical and vaccination history, boarding care, partial/paid invoices, stock and manager reporting.

| Evidence | Link |
| --- | --- |
| Narrated application walkthrough | [Watch the submitted video](https://drive.google.com/file/d/1XGYZjZTYHW7gmcUyHXd368MyR9EJjyaz/view?usp=sharing) |
| Extended initial walkthrough | [Watch the earlier 4:29 demo](https://drive.google.com/file/d/11mcA-I41KjPlaZd_iCXdTlF23emau8rG/view?usp=sharing) |
| Original screen capture | [Raw HD recording](https://github.com/Devvekariya711/odoo-jg-hackathon-2027/raw/refs/heads/demo-evidence/PashuMitra-Real-Demo-Raw.mp4) |
| Eleven desktop/mobile screenshots | [Download screenshot collection](https://github.com/Devvekariya711/odoo-jg-hackathon-2027/raw/refs/heads/demo-evidence/PashuMitra-Evidence.zip) |

## How it works

```mermaid
flowchart LR
    O["Owner portal /my/clinic"] --> P["Pet & owner records"]
    C["Clinic staff workspace"] --> P
    P --> S["Appointments & resources"]
    P --> M["Clinical history & vaccines"]
    P --> B["Boarding & daily care"]
    S --> I["Odoo invoicing"]
    B --> I
    I --> T["Odoo inventory"]
    I --> D["Manager dashboard"]
    B --> D
    M --> R["Queued reminders"]
    S --> R
```

- **Application:** Odoo 20.0 (`pashumitra_clinic` addon), Python models, XML views, portal templates and scheduled jobs.
- **Persistence:** PostgreSQL 17 via Odoo ORM; exclusion constraints protect concurrent overlapping reservations.
- **Security:** clinic-specific access groups and multi-company restrictions; clinical data restricted to authorized roles.
- **Native integrations:** Contacts, Mail, Portal, Invoicing, Inventory, product expiry and Indian localization.
- **Deployment:** Docker Compose with persistent database and Odoo volumes.

## Run locally

Prerequisites: Git, Docker Engine/Desktop and Docker Compose. The example below is for a disposable local development environment, not production.

```bash
git clone https://github.com/Devvekariya711/odoo-jg-hackathon-2027.git
cd odoo-jg-hackathon-2027
cp .env.example .env
docker compose config
docker compose up -d
```

Initialize a fresh demo database and install the addon:

```bash
docker compose exec -T odoo sh -ec 'exec odoo --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -d pashumitra -i pashumitra_clinic --with-demo --stop-after-init'
docker compose restart odoo
```

Open [Odoo at localhost:8069](http://localhost:8069/web/login?db=pashumitra), log in with the local Odoo demo account and open **PashuMitra**. Set the operator's time zone to Asia/Kolkata and assign the required clinic, accounting and inventory permissions. If you override the demo database name or HTTP port, update the commands and URL accordingly.

## Reproduce verification

Run the module suite on your initialized disposable demo database:

```bash
docker compose exec -T odoo sh -ec 'exec odoo --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -d pashumitra --http-port=8070 --stop-after-init -u pashumitra_clinic --test-tags=/pashumitra_clinic --log-level=test'
docker compose restart odoo
```

The final verification run on a fresh `clinic_final` database (code revision `b59677b`, 2 January 2027) recorded:

| Verification | Recorded result |
| --- | --- |
| Fresh demo installation & final module suite | 24 tests, zero failures or errors |
| Independent concurrent transactions | Five overlap constraints blocked and released correctly: pet, staff, room, kennel and boarding pet |
| Billing + stock | Demo invoice ₹2,700 + ₹135 sample GST; ₹1,417.50 partial payment and final ₹1,417.50 balance reconciled; stock 8 → 6 |
| Reminder idempotency | Two runs of each scheduled job left exactly two queued reminders, with no duplicate sends |
| Desktop/mobile browser checks | Zero overflow on checked screens, zero browser exceptions, console errors or HTTP 5xx |

Detailed commands, scripts, dataset values, and caveats are recorded in [the verification log](docs/ROADMAP.md). The older submission checklist there reflects its pre-recording checkpoint.

## Repository structure

```text
addons/pashumitra_clinic/   # Odoo model, views, security, demo data and tests
config/                    # Local Odoo configuration
scripts/                   # Demo data and verification scripts
docs/                      # Demo runbook, roadmap and verification results
docker-compose.yml         # Odoo and PostgreSQL services
.env.example               # Local development placeholders
```

## Configuration and honest limitations

- **Clinic operation:** drafts do not reserve slots. Review confirmed bookings when staff availability changes. Use the exact owner contact for portal access. Clinical visit rows require vet/manager access.
- **GST and accounting:** the 5% example split (2.5% CGST + 2.5% SGST) demonstrates localization only. Configure real tax rates, HSN/SAC codes, INR prices and journals with accounting validation.
- **Payments:** labels such as UPI and Card record a payment channel; they do not initiate transactions through a payment gateway.
- **Reminders:** queued Odoo appointment and vaccine emails were verified, but external SMTP delivery is unconfigured and untested. Demo email is isolated. WhatsApp integration is not implemented.
- **Packages:** the Annual Wellness pharmacy discount is applied at posting. Staff must manually verify the included visit/vaccine entitlements.
- **Stock:** direct clinic invoices must classify products on the Clinic tab; posting dispatches pharmacy/food from the first company warehouse. Keep this flow independent of other delivery orders; use credit notes and inventory returns for corrections.
- **Reporting:** posted sales are net of taxes and credit notes; open invoice balances, booked kennels and lifetime conversion are data-derived, not mock metrics. The dashboard is not a replacement for Accounting.
- **Production readiness:** pilot configuration, credential changes, backups, mail setup, accounting review and deployment hardening remain necessary.

## Contribution and review

The project was developed for the virtual round using Odoo 20.0 conventions (ORM constraints and unique indexes, Odoo 20 security definitions, native list/kanban views, and `--with-demo` on database initialization). Keep implementation on `main`, use meaningful commits and record actual verification results. Do not commit credentials or private judging links.

**PashuMitra Team · Ahmedabad · Odoo × JG University Hackathon 2027**

Addon license: LGPL-3 as declared in the module manifest.
