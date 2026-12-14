# Project status

**Phase 07 complete. Stop before Phase 08.** Read the [rentals and payments report](PHASE_07_REPORT.md) and [launch instructions](../README.md).

## Resume here

1. Read [engineering instructions](../AGENTS.md), the [proposal](project-proposal.pdf) and [administrator requirement](ADDITIONAL_REQUIREMENTS.md).
2. Use [requirements](REQUIREMENTS.md), [decisions and scenarios](DESIGN_DECISIONS.md), [architecture](ARCHITECTURE.md), [relational schema](RELATIONAL_SCHEMA.md) and [database design](DATABASE_DESIGN.md) as the current design. The [Phase 01 report](PHASE_01_REPORT.md) records earlier assumptions.
3. Open the [editable ER diagram](ER_DIAGRAM.drawio) in diagrams.net or view the [SVG](ER_DIAGRAM.svg). See the [Turkish review report](PHASE_02_REPORT.md) and [sequential plan](IMPLEMENTATION_PLAN.md).

## Completed work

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

- Await explicit Phase 08 approval for report screens, integration and the separate audited `rentals.internal_notes` migration. No installed schema changes or added dependencies in Phase 07. Demonstration data remains in Phase 09.
- Pickup assumes a license valid through its expiry date in Istanbul. Payment retries reuse one UUID within the open dialog. After closing it or restarting, check payment history before creating a new request. The desktop records payment methods and amounts only.
- Delay warnings reflect the latest list load. Use Refresh while a screen stays open. Completion records server time, flags actual overlaps and keeps expired bookings for manual cancellation. See the [scheduling service](../app/services/schedule.py).
- The existing owner login is intentionally shared for this local exercise. Raw SQL bypasses employee authorization. No role changes were made. Separate privileges before wider deployment. Agree on operator recovery and shared work leads.
- Tests expect a clean dedicated `car_rental_test` baseline. Never run them against development or in parallel. [Booking races](../tests/test_booking_race.py) commit shared fixtures and verify ownership before cleanup. [Rental and payment races](../tests/test_rental_races.py) require PostgreSQL 17 psql and create a disposable private schema from the baseline tables and triggers for independent commits. Check for synthetic leftovers after interruption.

## Maintenance rule

Update this file in every subsequent phase with the current scope, decisions, artifacts, verification, risks and next action. Synchronize diagrams when the model changes. Preserve historical reports and exclude secrets.
