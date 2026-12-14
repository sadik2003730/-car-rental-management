# Requirements and traceability

[Proposal](project-proposal.pdf) and [administrator addendum](ADDITIONAL_REQUIREMENTS.md) are authoritative. References P1, P2 and P3 identify its printed pages. AR-001 retains the instructor's identifier. B refers to the Phase 01 engineering brief, sections 2–6. Phase numbers link to the [implementation plan](IMPLEMENTATION_PLAN.md). Rows describe future acceptance conditions unless marked Phase 01.

## Product scope

One company operates several branches. Application users are employees. Customers are rental records. The SQL column uses Q for retrieval (DQL), M for changes (DML) and D for schema operations (DDL).

| ID | Observable outcome | Source | SQL | Phase |
|---|---|---|---|---|
| OPS-01 | A desktop user can manage branches, car models and vehicles across the company. Add, search and update each type, delete only unreferenced rows and deactivate vehicles with history. | P1 summary, P2 fleet | Q/M | 05 |
| OPS-02 | Register customers, edit contact and driving license details, and display each customer's reservation and rental histories. | P2 customers | Q/M | 05–07 |
| OPS-03 | Find active vehicles for a branch and date range. Exclude conflicting active reservations, rentals and scheduled maintenance. | P1 summary, P2 availability | Q | 06 |
| OPS-04 | Create or cancel a reservation. Recheck availability on save, reject a conflict and release cancelled time. | P2 reservations, P3 integrity | Q/M | 06 |
| OPS-05 | Convert a reservation into one rental. Record pickup and return details, update mileage and compute charges. | P2 rentals, P3 integrity | Q/M | 07 |
| OPS-06 | Maintain the extras catalog and associate selected services with rentals through rental_extras. | P2 scope and additional services | Q/M | 07 |
| OPS-07 | Record payments and show charges, amount paid and balance by rental. | P2 payments | Q/M | 07 |
| OPS-08 | Schedule maintenance, record completion and show maintenance history per vehicle. | P2 maintenance | Q/M | 06 |
| REP-01 | Show revenue by month. | P2 reports | Q | 08 |
| REP-02 | Show popular car models. | P2 reports | Q | 08 |
| REP-03 | Identify overdue rentals. | P2 reports | Q | 08 |
| REP-04 | Show outstanding balances. | P2 reports | Q | 08 |
| REP-05 | Show rental activity by branch. | P2 reports | Q | 08 |
| DDL-01 | An administrator setup utility runs handwritten scripts through psql to create tables, constraints, indexes and reporting views. | P1 tools, P2 setup | D | 03 |
| DDL-02 | A separate versioned upgrade adds optional internal notes to rentals using ALTER TABLE. Existing rentals remain readable. | P2 schema update | D | 08 |

## Administration and security

The instructor mandates AR-001. The addendum proposes implementation details that the brief requires in the design. SEC rows capture those engineering decisions separately.

| ID | Observable outcome | Source | Phase |
|---|---|---|---|
| AR-001 | An Admin manages users and system operations. Staff cannot invoke administrator functions. | Addendum, mandatory original requirement | 03–04, 08 |
| SEC-01 | Authenticate active accounts using Argon2id password hashes. Invalid and inactive logins do not open sessions. | Addendum, B4 | 04 |
| SEC-02 | Enforce Admin and Staff permissions in services on every protected use case, including direct calls. Display role-specific PyQt6 controls. | Addendum, B4 | 04–08 |
| SEC-03 | Admins can create and manage users, assign roles, activate and deactivate accounts. Changed permissions apply to existing sessions on the next operation. | Addendum, B4 | 04 |
| SEC-04 | Record administrative actions with time, actor, action, target and outcome. Exclude secrets. | Addendum, B4 | 03–04, 08 |
| SEC-05 | Provide a secure, one-time first Admin creation path without shared defaults or seed passwords. | B4 | 04 |

## Engineering, evidence and delivery

| ID | Acceptance condition | Source | Phase |
|---|---|---|---|
| ENG-01 | Use Python 3.14, PyQt6, PostgreSQL 17, Psycopg 3 and separate UI, services, repositories and database infrastructure. | P1 tools, B2–3 | 01–09 |
| ENG-02 | Handwrite all SQL including setup, views, upgrades, queries and seed loads. Bind data values. No ORM, query builder or SQL generation wizard. | P1 tools, P3 integrity, B3 | 03–09 |
| ENG-03 | Model the ten named domain tables and rental-to-extra many-to-many link. Enforce keys, uniqueness, valid dates, mileage progression and other value checks. | P2 scope, P3 integrity | 02–07 |
| ENG-04 | Use transactions and locks for reservations, rentals and maintenance. Concurrent conflicting writes cannot both succeed. Failure rolls back the whole operation. | P3 integrity, B3 | 06–07 |
| ENG-05 | Use Decimal and NUMERIC. Snapshot rental rates and extra prices per rental so catalog edits never change prior charges. | P3 integrity, B3 | 03, 07 |
| ENG-06 | Load database credentials from the environment, keep secrets out of Git and separate development from tests. | P1 tools, B2–3 | 01–09 |
| ENG-07 | Use English code, comments and technical docs, type hints and Ruff. Use VS Code, Git and GitHub for development. | P1 tools, B2–3 | 01–09 |
| QA-01 | Prepare reference records manually, including branches, models and extras. Use Faker for fictional customers with synthetic contact and license data. Generate coherent reservations, rentals, payments and maintenance with custom scripts and handwritten loads. | P1 summary, P3 test data | 03, 09 |
| QA-02 | Use unittest and a separate PostgreSQL test database. Cover completed rentals, cancelled bookings, overdue returns, unpaid balances, scheduled maintenance, date validity, nondecreasing mileage including zero distance, conflicts, rollback and payment math. | P1 tools, P3 test data | 03–09 |
| TEAM-01 | Each owner delivers screens, handwritten DDL/DQL/DML and tests for their module. Jointly deliver the diagrams.net ER diagram, schema review, integration, realistic demonstration and final documentation. | P1 tools, P3 work plan and schedule | 02–09 |
| INIT-01 | Deliver guidance, traceable design, plan, configuration and package skeleton only. Leave software, databases and Git history unchanged. Stop for Phase 02 approval. | B5–6 | 01 |

## Approved business decisions

Phase 02 resolves the original A1–A7 assumptions. These decisions govern the requirements above. The [decision record](DESIGN_DECISIONS.md) distinguishes implementation choices and walkthroughs from the approved rules.

| Ref | Approved rule | Coverage |
|---|---|---|
| A1 | Europe/Istanbul, inclusive start and exclusive end. Adjacent reservations are valid. | OPS-03–04, OPS-08 |
| A2 | Each reservation targets one vehicle. Pickup requires a reservation. Return to the original pickup branch. | OPS-04–05 |
| A3 | TRY, one day minimum, bill each started 24 hours. Extras once per selected quantity. Use Decimal with ROUND_HALF_UP to two places. Allow partial payments after return. Exclude deposits, refunds and separate late penalties. | OPS-05–07, ENG-05 |
| A4 | Recognize revenue by payment month and rank model popularity by pickup count. | REP-01–02 |
| A5 | Admin inherits Staff operations. Staff cannot manage accounts, roles, audit logs or schema upgrades. | AR-001, SEC-02–04 |
| A6 | Overdue rentals and unresolved overdue maintenance block new allocations. Flag affected reservations for manual staff resolution. | OPS-03–05, OPS-08, ENG-04 |
| A7 | Return mileage must be at least pickup mileage. Zero-distance rentals are valid. | OPS-05, ENG-03, QA-02 |

See [relational schema](RELATIONAL_SCHEMA.md) and [database design](DATABASE_DESIGN.md) for the baseline. The [Phase 01 report](PHASE_01_REPORT.md) is a historical record of earlier proposals.
