# Route · Car Rental Management System

CENG454 Database Applications · Fall 2026–2027

A Python 3.14 and PyQt6 desktop for a trusted local university environment. Admin and Staff can manage branches, models and vehicles in **Fleet** and open a customer's read-only history under **Customers**. Add a branch and a model before registering a vehicle.

In **Reservations** or **Maintenance**, choose a branch and an Istanbul time interval, optionally filter by model, then click **Find available vehicles**. Select a vehicle and an existing customer or enter the work description. Use **Refresh** to check for delays. Complete maintenance with **Mark complete**. In **Reservations**, filter by **Review required** to reconfirm a usable booking or cancel it and book again.

In **Extras**, add services and set one-time unit prices. In **Reservations**, select a confirmed booking during its interval and click **Pick up**. Confirm the mileage and any extra quantities. In **Rentals**, use **Return vehicle** to record the actual branch and odometer reading. **Rental details** shows the agreed prices. **Payments** lists returned rentals. Record the entire balance or a smaller amount. If the connection fails, retry in the same dialog or check **Payment history** before starting a new payment.

## Run the installed project

Open PowerShell at the repository root. The original workstation already has a development Admin and schema v2. Launch the application with the following command.

```powershell
.\.venv\Scripts\python.exe -m app
```

**Dashboard** shows current fleet counts, open rentals including overdue ones, future bookings, maintenance, outstanding TRY and current-month revenue. Use **Refresh** for a new snapshot. **Reports** supports all branches or a single original pickup branch and inclusive Istanbul months. The filter uses payment date for revenue, pickup for popularity and branch activity, due date for overdue rentals and return date for outstanding balances.

**Rentals → Rental details** lets staff edit internal notes until return. Notes remain readable afterward. Avoid putting credentials or sensitive personal information in notes.

Sign in with the application account. Admins can add users, edit usernames and display names, assign roles and change the **Account active** checkbox in **User Management**. **Administration** shows searchable audit history in Istanbul time. Staff do not have these controls. Sign out before leaving the workstation.

## Optional demonstration data

Run once in an interactive PowerShell terminal and sign in with a Route Admin when prompted.

```powershell
.\.venv\Scripts\python.exe -m scripts.load_demo --target dev --apply
```

This commits synthetic records to development. Faker seed 454 fixes the generated identities. Dates are relative to the first load so four bookings are ready for pickup immediately. Search for plates containing DEMO. Expect 4 branches, 15 models, 60 cars, 100 customers, 150 reservations, 80 rentals, 8 extra services, 70 receipts and 16 maintenance records. Another run detects the first immutable demo receipt and skips the import. It does not reset dates. A conflicting existing identifier aborts the entire transaction. No accounts are created or replaced. There is no automatic reset.

## Configure another checkout

1. Use Windows PowerShell, Python 3.14, the project virtual environment and PostgreSQL **17** with its client at `C:\Program Files\PostgreSQL\17\bin\psql.exe`. Do not change PostgreSQL 14. On a fresh environment install the pinned dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. The two empty databases must already exist. Copy [.env.example](.env.example) to an ignored local `.env` only if absent. Keep the host, port and database names as supplied. Set `DB_USER` to `car_rental_user` and supply `DB_PASSWORD` privately. Process environment values take precedence. Never commit this file or include the password in a command.
3. Run setup on test first. Proceed to development only after the suite succeeds.

```powershell
.\.venv\Scripts\python.exe -m scripts.setup_db --target test
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.setup_db --target dev
.\.venv\Scripts\python.exe -m scripts.create_admin
.\.venv\Scripts\python.exe -m scripts.upgrade_db --target dev
```

Setup checks the server, port, database and account before writing and again in psql. It installs the [baseline](sql/baseline.sql) atomically into the `rental` schema. Recognized v1 and v2 installations are skipped. A conflicting or unknown schema stops setup. Never drop objects to retry.

Run `scripts.create_admin` only on a fresh development installation. Choose a username of 3–64 letters (a–z), digits, dots, hyphens or underscores and a password of at least 12 characters. There are no default accounts. The upgrade command opens a private application Admin sign-in. **Administration → Upgrade to v2** runs the same audited [migration](sql/migrations/002_rental_notes.sql). Repeat execution checks the ledger without adding a second column or success event. Startup never runs DDL. The dedicated test baseline stays on v1 and exercises v2 in rollback-only transactions.

| Purpose | Endpoint | Database |
|---|---|---|
| Desktop and initial administrator | localhost:5433 | car_rental_dev |
| Integration tests only | localhost:5433 | car_rental_test |

**Local trust boundary.** Both database targets use the existing owner login by explicit project choice. Application roles are checked in services. Anyone with direct database access as that owner can bypass them, read password hashes or alter audit safeguards. Keep credentials on a trusted machine. Use separate restricted identities or a trusted service before wider deployment.

## Local checks

```powershell
.\.venv\Scripts\ruff.exe check --no-cache .
.\.venv\Scripts\ruff.exe format --check --no-cache .
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
git status --short --untracked-files=all
```

Run the integration suite alone on the empty test baseline. Most records roll back. The two-connection tests commit shared synthetic master data and one maintenance record, then remove their fixtures. Cleanup locks the maintenance table and verifies that only its own row exists before clearing it. An interrupted run may leave test fixtures. PostgreSQL identity sequences may advance. Run `.\.venv\Scripts\python.exe -B -m unittest tests.test_foundation -v` for offline checks.

Rental and payment races use the PostgreSQL 17 client to create a disposable `race_<uuid>` schema in `car_rental_test` from the same tables and integrity scripts. This lets independent connections commit protected receipts. The suite removes its private schema on completion and checks that it is gone. No installed trigger is disabled.

## Project guide

- [Project status](docs/PROJECT_STATUS.md) · [Turkish implementation report](docs/PHASE_03_04_REPORT.md) · [Engineering instructions](AGENTS.md)
- [Proposal](docs/project-proposal.pdf) · [Administrator addendum](docs/ADDITIONAL_REQUIREMENTS.md) · [Requirements](docs/REQUIREMENTS.md) · [Plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md) · [Decisions](docs/DESIGN_DECISIONS.md) · [Database design](docs/DATABASE_DESIGN.md) · [Schema](docs/RELATIONAL_SCHEMA.md)
- [Editable ER model](docs/ER_DIAGRAM.drawio) · [SVG](docs/ER_DIAGRAM.svg)

The shared proposal omits student identifiers. Keep the private original out of Git.
