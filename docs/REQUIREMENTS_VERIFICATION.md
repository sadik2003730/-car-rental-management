# Requirements verification

[Register](REQUIREMENTS.md) · [Proposal](project-proposal.pdf) · [Addendum](ADDITIONAL_REQUIREMENTS.md) · [Demo](DEMO_GUIDE.md)

All 32 register entries are mapped below. Evidence combines source inspection, PostgreSQL integration tests and automated offscreen Qt checks. Test names refer to modules under `tests/`. Manual presentation, workstation preferences and individual contributions require human confirmation.

| ID | Implementation | Evidence or qualification |
|---|---|---|
| OPS-01 | Fleet tabs and `services/catalog.py` | `test_catalog` covers CRUD, duplicates, stale edits and historical references. |
| OPS-02 | Customers and read-only history | `test_catalog` covers contact and license validation, empty, open and returned history. |
| OPS-03 | `repositories/schedule.available` | `test_schedule` covers branch, model, activity, conflicts and overdue blocks. |
| OPS-04 | Reservations, cancellation and review | `test_schedule` covers adjacency and release. `test_booking_race` checks revalidation after commit or rollback. |
| OPS-05 | `services/rentals.py` pickup and return | `test_rentals` checks one conversion, eligibility, branch, mileage and delays. |
| OPS-06 | Extras catalog and `rental_extras` | `test_rentals` checks selected quantities, changed offers and snapshots. |
| OPS-07 | Payments and receipt history | `test_rentals` and `test_rental_races` check partial, complete, duplicate and competing receipts. |
| OPS-08 | Maintenance page and schedule service | `test_schedule` checks conflicts, completion, plate history and affected bookings. |
| REP-01 | `monthly_revenue` by payment month | `test_reports` checks Istanbul midnight and receipt totals. |
| REP-02 | `popular_models` by pickups | `test_reports` checks ranking, 15 models and 80 pickups. |
| REP-03 | `overdue_rentals` by due month | `test_reports` verifies four open overdue rentals in the fresh fixture. |
| REP-04 | Positive `rental_balances` by return month | `test_reports` reconciles charges less receipts. `test_rentals` checks settlement in the UI. |
| REP-05 | `branch_activity` by pickup month | `test_reports` checks branch sums and original branch after transfer. |
| DDL-01 | `scripts/setup_db.py` and `sql/baseline.sql` via psql 17 | `test_database` checks installed v1 and replay. Race fixtures recreate protected tables in isolation. |
| DDL-02 | `sql/migrations/002_rental_notes.sql` and Admin upgrade | `test_upgrade` checks history, views, optional notes, replay, denial and failure rollback. |
| AR-001 | User Management and Administration | `test_database` and `test_upgrade` exercise Admin changes and Staff denial. |
| SEC-01 | Argon2id and in-memory sessions | `test_foundation` and `test_database` cover verification, invalid and inactive logins, logout. |
| SEC-02 | `Accounts` reauthorization and role navigation | `test_reports` visits permitted pages for both roles. Schedule and catalog tests revoke access mid-session. |
| SEC-03 | Account creation, edits, roles and activation | `test_database` checks access changes. `test_booking_race` checks concurrent Admin deactivation. |
| SEC-04 | `admin_audit_log` with structured fields and history guards | `test_database` checks atomic audit failure. `test_upgrade` checks outcomes. |
| SEC-05 | `scripts/create_admin.py` | `test_database` checks interactive confirmation and closed bootstrap. |
| ENG-01 | Python 3.14, PyQt6, Psycopg 3 and PostgreSQL 17 | Pinned packages checked. `app/ui` calls services, repositories use `app/db` connections. |
| ENG-02 | Handwritten SQL in `sql/` and `app/repositories/` | Reviewed fixed statements, bound values and dependency list. No ORM or query builder. |
| ENG-03 | 10 domain and 3 administration tables | Baseline catalog, ER model and tests verify 13 tables, 15 FKs, uniqueness, dates and mileage. |
| ENG-04 | Vehicle locks, fresh checks and atomic transactions | `test_booking_race` and `test_rental_races` observe blocking across independent connections and verify final rows. |
| ENG-05 | NUMERIC, Decimal and frozen prices | `test_rentals` checks started days, rounding, quantities and historical pricing. |
| ENG-06 | Ignored local environment and explicit targets | `test_foundation` rejects mismatches. Git exclusions and staged data checked. |
| ENG-07 | Typed English source, technical docs, Ruff and Git | Lint, format and Git checks. VS Code is the declared IDE. Editor usage cannot be inferred from commits. |
| QA-01 | `scripts/load_demo.py` and `services/demo.py` | `test_reports` checks reference data, Faker fixtures, charges, collisions and safe replay. |
| QA-02 | `unittest` on `car_rental_test` | Full suite, independent races, rollback and post-run protection checks. See [results](FINAL_REPORT.md). |
| TEAM-01 | Fleet, customers, scheduling, rentals and reporting delivered with SQL, tests, [ER](ER_DIAGRAM.drawio) and guide | Artifacts reviewed. Team members must confirm their own contributions and present the demo. |
| INIT-01 | Phase 01 scope and handoff | Historical evidence in [Phase 01 report](PHASE_01_REPORT.md). Later implementation followed approval. |
