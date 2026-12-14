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
| QA-02 | Use unittest and a separate PostgreSQL test database. Cover completed rentals, cancelled bookings, overdue returns, unpaid balances, scheduled maintenance, date validity, increasing mileage, conflicts, rollback and payment math. | P1 tools, P3 test data | 03–09 |
| TEAM-01 | Each owner delivers screens, handwritten DDL/DQL/DML and tests for their module. Jointly deliver the diagrams.net ER diagram, schema review, integration, realistic demonstration and final documentation. | P1 tools, P3 work plan and schedule | 02–09 |
| INIT-01 | Deliver guidance, traceable design, plan, configuration and package skeleton only. Leave software, databases and Git history unchanged. Stop for Phase 02 approval. | B5–6 | 01 |

## Assumptions to confirm

These are proposals for review. Changing one requires revisiting the linked acceptance tests and design.

| Ref | Working assumption | Decision needed |
|---|---|---|
| A1 | Use timezone-aware pickup and due times, with an inclusive start and exclusive end. Interpret date-only input at local midnight in Europe/Istanbul. Adjacent bookings are allowed. | Confirm date granularity, end-day inclusion and timezone. |
| A2 | Each reservation selects a specific car. Pickup requires a reservation. The return branch equals the pickup branch. Block changes to the car's branch while commitments exist. | Confirm walk-ins, transfers and one-way returns. |
| A3 | Bill started 24-hour periods, minimum one, at the model rate at pickup. Charge extras once per unit. Use one currency with two decimals and half-up rounding. Accept positive partial payments up to the outstanding final charge after return. | Confirm currency, rate source, late fees, deposits, refunds, payment timing and rounding. |
| A4 | Count revenue by local payment month, popularity by number of pickups and branch activity by pickup branch. Include open rentals in pickup counts. Overdue means still open past due. Balance report includes unpaid returned rentals. | Confirm recognition basis, report periods and metrics. |
| A5 | Admin inherits Staff operations and manages accounts, audit review and controlled upgrades. Staff can run all operational reports. No branch restriction. Preserve at least one active Admin. | Confirm role boundaries, system operations, account recovery and who owns administration work. |
| A6 | Block new allocations after an overdue rental or unfinished overdue maintenance until release. Flag affected future reservations for staff resolution. Actual returns and completions must remain recordable. | Confirm delay handling and reassignment policy. |
| A7 | Use unique normalized plates, branch codes, usernames and license identifiers. Require strictly greater mileage at return. | Confirm identifier scope and whether zero-distance returns are permitted. |

See [database design](DATABASE_DESIGN.md) for proposed fields and indexes. Column choices and technical tables are design decisions. The proposal names ten business tables and leaves their detailed structure open.
