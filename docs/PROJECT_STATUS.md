# Project status

**Phase 10 complete.** See the [debugging report and manual checklist](DEBUGGING_REPORT.md), [Phase 09 report](FINAL_REPORT.md), [verification matrix](REQUIREMENTS_VERIFICATION.md), [demo and SQL guide](DEMO_GUIDE.md) and [launch commands](../README.md).

## Resume here

1. Read [engineering instructions](../AGENTS.md), the [proposal](project-proposal.pdf) and [administrator requirement](ADDITIONAL_REQUIREMENTS.md).
2. Use [requirements](REQUIREMENTS.md), [decisions and scenarios](DESIGN_DECISIONS.md), [architecture](ARCHITECTURE.md), [relational schema](RELATIONAL_SCHEMA.md) and [database design](DATABASE_DESIGN.md) as the current design. The [Phase 01 report](PHASE_01_REPORT.md) records earlier assumptions.
3. Open the [editable ER diagram](ER_DIAGRAM.drawio) in diagrams.net or view the [SVG](ER_DIAGRAM.svg). See the [Turkish review report](PHASE_02_REPORT.md) and [sequential plan](IMPLEMENTATION_PLAN.md).

## Completed work

- Phase 10 reviewed the full application against the proposal, AR-001 and A1–A7. Fixed multi-day pickup validation, invalid date and Unicode handling, administrative failure logging, revoked-session dialogs, stale rental and report displays, inconsistent reads and misleading database errors. Setup and upgrade now verify database protections. No model, baseline, migration or dependency changes.
- At `93bd1d9` all 65 tests passed. After fixes all 77 passed on PostgreSQL 17.12 in `car_rental_test`. Both roles, modal workflows, competing sessions, rollback, v2 replay, five reports, Ruff, dependencies and offscreen startup passed. Final v1 checks found 11 empty operational and user tables, 17 application and 60 FK triggers enabled, no unvalidated constraints or leftover race schemas. No development connection or data changes.

- Phase 09 reviewed all 32 requirements, refined compact layouts, account search feedback, pickup ordering and filters, report labels and keyboard actions. Booking races now share the isolated PostgreSQL fixture. Added tests for competing reservations, concurrent Admin changes and compact navigation. Extended the payment workflow through reporting.
- Final validation on PostgreSQL 17.12 passed all 65 tests, Ruff lint and formatting, dependency checks, offscreen startup and 12 demonstration queries. All 11 user and operational tables were empty after rollback. All 17 application triggers and FK triggers were enabled. No unvalidated constraints or race schemas remained. Development data, schema and accounts were untouched in Phase 09.

- Phase 08 delivered the database dashboard, all five reports with original branch and local month filters, authenticated notes upgrade and explicit Faker loader (REP-01–05, DDL-02, AR-001, SEC-04, QA-01–02). The approved Phase 08 scope brought demonstration data forward. No new dependencies.
- Version 2 was validated on test first. The operator signed in privately to upgrade development. One matching successful audit event and ledger entry, all five views and the existing account were verified. Test stays at v1 with upgrades exercised inside rollback-only transactions. Baseline diagrams remain v1. See [schema delta](RELATIONAL_SCHEMA.md#version-2--rental-notes).
- All 62 tests passed including eight new cases. Both roles navigated every permitted screen offscreen. Ruff and startup passed. The final test check found all 11 user and operational tables empty, all 17 installed triggers enabled and no leftover race schema.
- Phase 07 delivered pickup from Reservations, returns and charge details in Rentals, the Extras catalog and full or partial payments with history for both roles (OPS-02, OPS-05–07, ENG-04–05, SEC-02). [Rental services](../app/services/rentals.py) reuse vehicle locks and review flags. All 54 tests passed, including 18 new tests. Ruff, offscreen startup and both desktop roles passed. All 11 business and user tables were empty afterward, all 17 installed triggers were enabled and no race schema remained.
- Phase 06 delivered shared availability, reservation creation, cancellation and review, maintenance scheduling, completion and per-vehicle history for Admin and Staff (OPS-03–04, OPS-08, ENG-04, SEC-02). No migration or new dependency. All 36 tests passed on the isolated test configuration, including two independent-connection races. Ruff and offscreen Qt checks passed. All 11 business and user tables were empty after testing. Booking and maintenance guards were enabled.
- [Phase 05](PHASE_05_REPORT.md) delivered branch, model, vehicle and customer CRUD with search, filters and read-only customer history for both roles (OPS-01–02). No migration is required. All 24 tests passed, including 11 new tests. The test database was checked for leftover fixtures. Ruff and offscreen startup passed.
- Phase 01 established project guidance, 32 traceable requirements, architecture, isolated configuration, package skeletons and development checks.
- Phase 02 reviewed 13 tables, 87 columns and 15 FKs, cardinalities, optionality, normalization, indexes, transitions, historical prices, concurrency, account safeguards and privilege separation. The two diagram formats and relational catalog were checked together.
- Phases 03–04 installed argon2-cffi 25.1.0 and baseline v1 in schema `rental` on both PostgreSQL 17.12 targets. Test validation preceded development. The 87 columns, 13 PKs, 15 FKs and five views matched. Setup and one ledger entry are present. No application accounts were seeded.
- Implemented setup, checked Psycopg transactions, one-time interactive bootstrap, login/logout, service authorization, user management, last-Admin protection and audit history. Verified with unittest, offscreen PyQt6, Ruff and import checks. The operator creates the first Admin with `.\.venv\Scripts\python.exe -m scripts.create_admin` and launches via `.\.venv\Scripts\python.exe -m app`.

## Approved rules

- **A1–A2** Europe/Istanbul, adjacent [start, end) reservations allowed, one specific car, reservation required for pickup, original branch required for return.
- **A3–A4** TRY with Decimal ROUND_HALF_UP to two places, minimum one started 24-hour day, extras once per quantity and partial payments after return. No deposits, refunds or separate late fees. Count revenue by payment month and model popularity by pickups.
- **A5** Admin inherits Staff operations. Staff cannot administer accounts, roles, audit logs or upgrades.
- **A6–A7** Overdue rentals and unresolved overdue maintenance block allocations. Staff resolve affected reservations manually. Equal odometer readings are valid.

## Open issues and next steps

- Phase 10 ends at review, fixes, verification and publication to origin/main. Further implementation requires explicit scope. The operator checklist includes real Windows interaction, a fresh installation on a separate machine and recovery after a genuine connection interruption. The trusted owner model and synchronous UI remain. An extreme late charge beyond NUMERIC(12,2) needs operator resolution.
- Walk through the instructor demo on the presentation computer, including Windows scaling, keyboard navigation and live role switching. Confirm individual team contributions. No further development phase is scheduled.
- The demo was validated in rollback-only tests. It was not loaded into development during implementation. To persist it run `.\.venv\Scripts\python.exe -m scripts.load_demo --target dev --apply` with a Route Admin. The first load sets dates relative to Istanbul time. Replays skip existing data. Use Refresh after loading. Open rental notes are editable until return.
- Pickup assumes a license valid through its expiry date in Istanbul. Payment retries reuse one UUID within the open dialog. After closing it or restarting, check payment history before creating a new request. The desktop records payment methods and amounts only.
- Delay warnings reflect the latest list load. Use Refresh while a screen stays open. Completion records server time, flags actual overlaps and keeps expired bookings for manual cancellation. See the [scheduling service](../app/services/schedule.py).
- The existing owner login is intentionally shared for this local exercise. Raw SQL bypasses employee authorization. No role changes were made. Separate privileges before wider deployment. Agree on operator recovery and shared work leads.
- Tests expect a clean dedicated `car_rental_test` baseline. Never run them against development or in parallel. [Shared race fixture](../tests/race_db.py) uses PostgreSQL 17 psql to isolate independent commits. After interruption inspect for leftover test schemas.

## Maintenance rule

Update this file in every subsequent phase with the current scope, decisions, artifacts, verification, risks and next action. Synchronize diagrams when the model changes. Preserve historical reports and exclude secrets.
