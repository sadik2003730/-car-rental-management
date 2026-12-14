# Project status

**Current phase · 02 complete, awaiting explicit approval for Phase 03.** Phase 01 was approved by the supervisor. The repository contains documentation and package skeletons. There is no applied application schema, runnable application or test suite.

## Resume here

1. Read [engineering instructions](../AGENTS.md), the [proposal](project-proposal.pdf) and [administrator requirement](ADDITIONAL_REQUIREMENTS.md).
2. Use [requirements](REQUIREMENTS.md), [decisions and scenarios](DESIGN_DECISIONS.md), [architecture](ARCHITECTURE.md), [relational schema](RELATIONAL_SCHEMA.md) and [database design](DATABASE_DESIGN.md) as the current design. The [Phase 01 report](PHASE_01_REPORT.md) records earlier assumptions.
3. Open the [editable ER diagram](ER_DIAGRAM.drawio) in diagrams.net or view the [SVG](ER_DIAGRAM.svg). See the [Turkish review report](PHASE_02_REPORT.md) and [sequential plan](IMPLEMENTATION_PLAN.md).

## Completed work

- Phase 01 established project guidance, 32 traceable requirements, architecture, isolated configuration, package skeletons and development checks.
- Phase 02 reviewed 13 tables, 87 columns and 15 FKs, cardinalities, optionality, normalization, indexes, transitions, historical prices, concurrency, account safeguards and privilege separation. The two diagram formats and relational catalog were checked together.
- Review evidence covers static checks and scenarios. No live database, timing, privilege or concurrency tests have been executed. No DDL, account changes, dependency installations or feature implementation occurred.

## Approved rules

- **A1–A2** Europe/Istanbul, adjacent [start, end) reservations allowed, one specific car, reservation required for pickup, original branch required for return.
- **A3–A4** TRY with Decimal ROUND_HALF_UP to two places, minimum one started 24-hour day, extras once per quantity and partial payments after return. No deposits, refunds or separate late fees. Count revenue by payment month and model popularity by pickups.
- **A5** Admin inherits Staff operations. Staff cannot administer accounts, roles, audit logs or upgrades.
- **A6–A7** Overdue rentals and unresolved overdue maintenance block allocations. Staff resolve affected reservations manually. Equal odometer readings are valid.

## Open issues and next steps

- Await explicit approval before Phase 03. Then confirm the target and authorize any provisioning separately. Inventory owners and effective grants. Keep owner credentials out of the application and separate runtime, migration and account administration access.
- Confirm shared leads for administration, infrastructure and cross-module reports, an operator recovery procedure and the deployment trust boundary. Until then the team shares these responsibilities. The three original module assignments remain unchanged.
- Phase 03 covers configuration, connection and transaction infrastructure, reviewed handwritten baseline DDL and views, setup tooling, isolation checks and synthetic data preparation. Keep rentals.internal_notes out of baseline for Phase 08. Use only car_rental_test for integration tests.
- The authentication dependency argon2-cffi remains uninstalled pending approval. Validate constraint behavior, audit failures, lock races and index choices against PostgreSQL 17 in the scheduled phases.

## Maintenance rule

Update this file in every subsequent phase and at handoff. Record the current phase, completed artifacts, changed decisions, tests actually run, open risks, approved scope and next action. Synchronize both diagrams and the schema after model changes. Keep historical reports intact. Never record credentials, personal data or secrets here.
