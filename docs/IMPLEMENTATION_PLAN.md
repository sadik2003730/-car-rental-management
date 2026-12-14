# Implementation plan

Follow the phases in order. Weeks follow the proposal's six-week schedule. The [requirements register](REQUIREMENTS.md) maps acceptance outcomes to sources. Phases 01–04 are complete. **Phase 05 requires explicit approval.** See the [handoff](PROJECT_STATUS.md) and [review evidence](PHASE_02_REPORT.md). Later work is planned only.

## Ownership from proposal page 3

| Owner | Module responsibility |
|---|---|
| Member 1 | Branches, models, cars, maintenance and fleet queries |
| Member 2 | Customers, availability, reservations, conflicts and customer histories |
| Member 3 | Rentals, returns, extras, payments, charge calculations and financial reports |
| All members | diagrams.net ER diagram, schema review, integration and final documentation |

Each owner contributes screens, handwritten DDL, DQL and DML, and tests. Administration, shared infrastructure and cross-module reporting remain joint responsibilities pending named leads. The addendum does not assign them.

## 01 · Initialization and architecture · Week 1

- **Depends on** the two authoritative documents and the configured environment.
- **Deliver** project guidance, traceability, design, plan, package skeleton and version-matched configuration (INIT-01, ENG-01, ENG-06–07).
- **Accept when** the scope includes AR-001, all proposal workflows and both DDL milestones. No schema, data, application behavior or installed package changes.
- **Verify** source integrity, links, dependency versions, package imports, Git exclusions, Ruff lint and formatting. Empty test discovery is expected in the two design phases.

## 02 · ER model and design review · Week 1

- **Depends on** Phase 01 approval.
- **Deliver** diagrams.net ER diagram and reviewable export, relational schema, ownership decisions, role matrix, setup privileges and a decision record for A1–A7 (TEAM-01, ENG-03, AR-001).
- **Accept when** every FK, cardinality, lifecycle, report definition and invariant maps to a requirement. Review the proposed 13 tables and confirm that notes remain outside the baseline.
- **Verify** by walking through cancellation, conversion, a delayed return, payment totals, two concurrent bookings, bootstrap and concurrent Admin changes against the diagram. Review the future Argon2id dependency before installation.

## 03 · Database foundation · Week 2

Phases 03–04 were combined. See the [implementation report](PHASE_03_04_REPORT.md). The approved scope uses the trusted local login and rollback-only test fixtures. The demonstration generator is deferred to the later operational phases.

- **Depends on** explicit Phase 03 approval, the [reviewed schema](RELATIONAL_SCHEMA.md), an approved privilege plan and explicit target selection.
- **Deliver** typed configuration, connection and transaction helpers, handwritten baseline, administrator psql setup utility, migration ledger, five views and isolated test fixtures (DDL-01, ENG-01–03, ENG-05–06, SEC-04, QA-01–02).
- **Accept when** clean test setup succeeds, version replay is safe, bad targets fail closed and baseline rentals lack internal notes. Prepare full synthetic scenarios once workflows exist. Keep credentials and accounts out of seed data.
- **Test** with unittest, including target refusal before writes, clean setup, FK, unique and check failures, version order, failed setup rollback and synthetic data consistency. Use only car_rental_test for integration tests.

## 04 · Authentication and administration · Weeks 2–3

- **Depends on** Phase 03, an approved Argon2id dependency and agreed operator privileges.
- **Deliver** first Admin command, authentication, session and service policy, login and role-specific navigation, user management, audit writes and review (AR-001, SEC-01–05).
- **Accept when** concurrent bootstrap produces one Admin, Staff cannot administer even through services, permission changes take effect and every successful administrative change has an audit entry.
- **Test** wrong passwords, disabled accounts, salted hash verification, session invalidation, user creation, edits, activation, role changes, simultaneous last-Admin changes, denied actions, audit rollback and secret redaction. Check both GUI roles.

## 05 · Fleet and customers · Week 3

- **Depends on** Phase 04 services and access checks.
- **Deliver** repositories, services and screens for OPS-01–02 with customer history queries.
- **Accept when** users can find, create and update records, delete eligible rows, deactivate referenced vehicles and edit license details without losing history.
- **Test** duplicate plates and licenses, restricted deletion, mileage decreases, inactive fleet filtering and empty histories. Repeat histories with linked records in Phases 06–07.

## 06 · Availability, reservations and maintenance · Weeks 3–4

- **Depends on** Phase 05 and reviewed interval rules.
- **Deliver** one shared availability policy, branch search, reservation creation and cancellation, maintenance scheduling, completion and histories (OPS-03–04, OPS-08, ENG-04).
- **Accept when** the save recheck rejects stale selections and all scheduling writers use the same car lock protocol.
- **Test** invalid, adjacent and nested intervals, inactive vehicles, different branches, cancellation, overdue review flags and maintenance release. Coordinate two independent connections with synchronization barriers and bounded waits. Race reservation against reservation and maintenance. Verify one conflicting commit, success after rollback and independent cars.

## 07 · Rentals, extras and settlement · Week 4

- **Depends on** Phase 06 locking and Phase 02 billing decisions.
- **Deliver** pickup, conversion, return, extra selection and catalog management, charges, payments and populated histories (OPS-02, OPS-05–07, ENG-04–05).
- **Accept when** one reservation produces at most one rental, prices remain reproducible after edits, mileage never decreases and balances reconcile to receipts.
- **Test** pickup against cancellation, duplicate pickup, rental against maintenance, overdue blocking, late return, wrong branch, zero distance, decreasing mileage and rollback after conversion. Check day boundaries, quantity, rate changes, fractional totals, partial, duplicate (including after full settlement), mismatched retry and concurrent payments, overpayment and multiple extras with multiple receipts.

## 08 · Reporting, upgrade and integration · Week 5

- **Depends on** Phase 07 and the audited Admin path.
- **Deliver** all five report screens and queries, integrated navigation and a separate versioned ALTER TABLE script adding nullable rentals.internal_notes through the controlled upgrade utility (REP-01–05, DDL-02, AR-001).
- **Accept when** reports agree with independent expected totals and the upgrade preserves historical rentals and views. Staff cannot trigger the upgrade. Record actor, version and outcome.
- **Test** month boundaries, model rankings, overdue status, unpaid amounts, branch transfers, missing payments and duplicate join counts. Exercise upgrade with existing rows, null and populated notes, denied access, failure rollback and repeat execution.

## 09 · Demonstration and delivery · Week 6

- **Depends on** integrated Phase 08.
- **Deliver** reproducible manual reference and Faker scenarios, final ER diagram, setup instructions, test evidence, demonstration and joint report (QA-01–02, TEAM-01).
- **Accept when** each requirement has evidence, all roles and workflows can be demonstrated from synthetic records, and the team can reproduce setup and upgrade.
- **Test** the complete unittest suite against the isolated test target, all concurrency and rollback cases, Ruff checks and manual Admin and Staff walkthroughs. Include completed rentals, cancellations, overdue returns, outstanding balances and scheduled maintenance. Inspect Git changes for secrets, real personal data and generated files.
