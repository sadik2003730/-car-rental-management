# Project status

**Phases 03–04 complete. Stop before Phase 05.** Phase 02 was approved. Read the [combined report](PHASE_03_04_REPORT.md) and [launch instructions](../README.md).

## Resume here

1. Read [engineering instructions](../AGENTS.md), the [proposal](project-proposal.pdf) and [administrator requirement](ADDITIONAL_REQUIREMENTS.md).
2. Use [requirements](REQUIREMENTS.md), [decisions and scenarios](DESIGN_DECISIONS.md), [architecture](ARCHITECTURE.md), [relational schema](RELATIONAL_SCHEMA.md) and [database design](DATABASE_DESIGN.md) as the current design. The [Phase 01 report](PHASE_01_REPORT.md) records earlier assumptions.
3. Open the [editable ER diagram](ER_DIAGRAM.drawio) in diagrams.net or view the [SVG](ER_DIAGRAM.svg). See the [Turkish review report](PHASE_02_REPORT.md) and [sequential plan](IMPLEMENTATION_PLAN.md).

## Completed work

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

- Await explicit approval for Phase 05 (fleet and customers). Operational screen entries are placeholders. Keep the separate notes migration for Phase 08. Synthetic demonstration data, report screens and end-to-end operational race tests are still future work.
- The existing owner login is intentionally shared for this local exercise. Raw SQL bypasses employee authorization. No role changes were made. Separate privileges before wider deployment. Agree on operator recovery and shared work leads.
- Tests expect a clean dedicated `car_rental_test` baseline. Never run them against development.

## Maintenance rule

Update this file in every subsequent phase with the current scope, decisions, artifacts, verification, risks and next action. Synchronize diagrams when the model changes. Preserve historical reports and exclude secrets.
