# Engineering instructions

## Scope and source priority

- Read [the complete proposal](docs/project-proposal.pdf) and [the administrator addendum](docs/ADDITIONAL_REQUIREMENTS.md) before changing the project. Both are authoritative. AR-001 is mandatory. Preserve the originals.
- Consult [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [database design](docs/DATABASE_DESIGN.md) and [plan](docs/IMPLEMENTATION_PLAN.md). Trace work to requirement IDs and document unresolved choices as assumptions. Keep the register and design consistent when decisions change.
- Work within the approved phase. Phase 08 is complete. Do not begin Phase 09 without explicit approval. Avoid unrelated edits, system changes, unapproved installations, commits and pushes. Preserve user changes.
- Read [project status](docs/PROJECT_STATUS.md) before work and update it during every subsequent phase with decisions, completed work, verification, remaining risks and the next approval boundary. Use the [approved decisions](docs/DESIGN_DECISIONS.md) and [schema](docs/RELATIONAL_SCHEMA.md). Keep both ER files synchronized with changes.

## Code and boundaries

- Use the project's Windows PowerShell environment and `.venv` with Python 3.14. Use English identifiers, comments and technical documentation. Add Python type hints, short focused functions, explicit error types and Ruff checks using pyproject.toml.
- Keep PyQt6 in `app/ui`. Call services for all use cases. Enforce authorization, business invariants and transaction scope in `app/services`. Keep handwritten queries and row mapping in `app/repositories` and configuration, Psycopg 3 connections and transaction plumbing in `app/db`. No business rules or database calls in widgets.
- Use parameter binding for all values. Select identifiers from reviewed fixed statements. Never interpolate input into SQL. No ORM, query builder, SQL generator or wizard, including for setup, migrations and synthetic loads.
- Use Decimal and PostgreSQL NUMERIC for money. Freeze the rate and extra prices for each rental. Calculate historical charges from snapshots. Prevent duplicate receipts and validate balances under a rental lock.

## Database safety

- Target only PostgreSQL 17 at localhost port 5433. Leave PostgreSQL 14 and system settings untouched. Use the explicit version 17 psql client for authorized scripts. Never rely on default ports or implicit databases.
- Use car_rental_dev for local development and car_rental_test exclusively for tests. Require distinct names, explicit selection and a server identity check before writes. Never fall back from tests to development. No schema or data changes as an import or GUI startup side effect.
- For this trusted local project the operator approved the existing owner login. Never distribute owner credentials or use this model on untrusted clients. Keep baseline setup and ordered, versioned migrations separate. Run reviewed DDL through the administrator utility. Keep nullable rentals.internal_notes in version 2 only. Validate upgrades on test in rollback-only sessions. Protect historical rows with keys and restrictive foreign keys.
- Share one transaction and connection per atomic operation. Repositories never commit. Roll back and release resources on failure. Do not hold locks across UI interactions.
- Follow the [scheduling protocol](docs/DATABASE_DESIGN.md#cross-table-scheduling-protocol) in every writer. Lock cars in stable order before dependent rows. Recheck reservations, rentals and maintenance in a fresh statement after locking. Search results alone cannot authorize a save. Include returns, cancellation, completion, transfers and imports in concurrency reviews.

## Security and privacy

- Read credentials from environment variables. Keep local `.env` ignored and `.env.example` free of secrets. Never expose passwords, hashes, connection strings, personal data or sensitive SQL parameters in code, logs, test output or commits.
- Authenticate with Argon2id. Use a controlled, one-time bootstrap without default credentials. Recheck current account status and role in services, deny by default and mirror permissions in the GUI. Guard the last active Admin. Audit user, role, status and system changes atomically. Separate application roles from database grants.
- Use manually prepared reference data, Faker and custom scripts with synthetic contacts and license IDs. Never copy live customer details into fixtures.

## Verification and completion

- Add unittest coverage with each behavior change. Test services without Qt and use isolated PostgreSQL integration tests for constraints, handwritten SQL, audit, upgrades and rollback. Use independent connections for races and assert final state. Include denied and inactive users, stale sessions, pricing changes and boundary cases. Check both GUI roles for screen changes.
- Run the [README checks](README.md#local-checks) from the root. For implemented workflows, zero discovered tests is insufficient. Report any skipped checks and why.
- Review changed files and Git exclusions, update documentation, link acceptance evidence to requirement IDs and record remaining assumptions and risks. Report results and stop at the requested phase boundary.
