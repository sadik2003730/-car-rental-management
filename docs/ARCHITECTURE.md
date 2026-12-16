# Desktop application architecture

Phases 03–04 implement database access, authentication and administration. Operational workflows below describe later phases. See the [requirements and decisions](REQUIREMENTS.md) and [database contract](DATABASE_DESIGN.md).

## Responsibility and dependency direction

```text
PyQt6 screens and controllers  →  services  →  repositories  →  database infrastructure
Operator commands              →  services                       ↓
                                                     Psycopg 3 / PostgreSQL 17
```

| Boundary | Owns | Must keep out |
|---|---|---|
| `app/ui` | Screen state, input conversion, role-specific navigation, rendering typed results, localized error messages | SQL, password verification, pricing and permission decisions |
| `app/services` | Use cases, validation, identity, access policy, Decimal calculations and transaction scope | Widget types, SQL strings and process environment reads |
| `app/repositories` | Explicit projections, handwritten parameterized SQL, row mapping and lock requests on the supplied connection | Commits, GUI objects and independent authorization policy |
| `app/db` | Environment parsing, database selection, Psycopg connection lifecycle, transaction context and database exception classification | Business rules and PyQt6 |
| `scripts`, `sql/` | Operator entry points, reviewed setup SQL, versioned migrations and synthetic data inputs | Silent startup DDL, plaintext secrets and generated SQL |

The desktop entry point supplies a configured account service to the window. Each service call passes the transaction connection to handwritten repository functions. Lower layers never import the UI. Return typed records, not cursors or live connections. The local build makes synchronous calls with bounded database timeouts. Move slow operations off the Qt event thread if the workload grows. Never share a transaction between workers or wait for a dialog while holding locks.

## Identity, roles and system operations

AR-001 and SEC-01–05 apply to the desktop and command-line entry points. Permissions follow A5. Deny any action absent from the policy.

| Operation | Anonymous | Staff | Admin |
|---|---|---|---|
| Sign in | Yes | — | — |
| Fleet, customers, maintenance, reservations, rentals, extras and payments | No | Yes | Yes |
| Operational and financial reports | No | Yes | Yes |
| List, create and edit accounts, change roles, activate or deactivate | No | No | Yes |
| Inspect administrative audit history and request approved upgrades | No | No | Yes |

**First installation.** A trusted local database operator explicitly selects the target and runs the setup utility through psql with appropriate DDL privileges. This is a pre-login operation restricted to an empty application schema. Record setup in the new ledger and audit table within the baseline transaction. No user is seeded. The PostgreSQL login and the application's Admin role have distinct responsibilities. Do not give a desktop user arbitrary SQL execution or elevation through a role change.

**First Admin.** Provide a separate local operator command after setup. Require authorized operator access and an interactive username and hidden, confirmed password. No default, command-line password, log entry or committed credential is permitted. Hash before taking locks. Serialize bootstrap and all account changes with the same transaction-scoped PostgreSQL advisory lock. Recheck that users is empty under the lock. Insert exactly one active Admin and the bootstrap audit event in one transaction. Reject further attempts, including when all accounts are disabled. Recovery after loss of access needs an explicit operator procedure for review.

**Sign-in.** Use `argon2-cffi` with Argon2id, with a fresh random salt per password and an encoded hash containing its work parameters. Benchmark on the target machine against [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#argon2id). Verify through the library, rehash after successful login when parameters change and avoid exposing hash records outside the authentication path. Use generic failure messages for unknown, invalid or disabled accounts. Perform expensive verification outside long-lived transactions, then recheck the active flag and unchanged hash before issuing an in-memory session. Clear session state on logout.

**Authorization.** The service owns the session and resolves the actor ID from it. Ignore any role supplied by widgets. For each protected operation, reload the active account and current role, hold a shared row lock through protected mutations and deny inactive, missing or unauthorized actors. Refresh navigation when permissions change. Direct calls must fail under the same conditions as hidden actions. For account changes acquire the advisory lock before reading actor and target under shared row locks, reauthorize, and ensure at least one active Admin will remain. This handles concurrent demotions and deactivations. Never delete a referenced identity.

**Audit.** Write successful user and system changes with actor, target, action, safe before/after fields, time and outcome in the same transaction. Roll back changes on audit failure. After rollback record denied or failed administrative attempts in an independent short transaction where possible. Report audit unavailability through sanitized operator diagnostics. Never expose password hashes, license values, connection strings or raw SQL parameters in logs. For a future upgrade, the authorized operator utility must use a reviewed script, verify the actor's current rights in the execution transaction and record the version and audit event before commit. A failed first installation may only have operator diagnostics if no schema exists.

## Database ownership and least privilege

The Phase 03–04 request selects a trusted local desktop using the existing `car_rental_user` login for setup and runtime. Read-only checks on both PostgreSQL 17.12 targets confirmed database ownership, CONNECT and CREATE, no additional memberships, and no superuser, role-creation or database-creation privileges. The public schema was empty in each target. No cluster privileges or memberships were changed.

Keep the application in the dedicated `rental` schema with no PUBLIC access. Use explicit target identity checks in Psycopg and psql, a fixed search path and one short transaction per service call. No SECURITY DEFINER routines or application-managed PostgreSQL roles are required. The desktop has no setup or arbitrary SQL control.

**Trust boundary.** This deliberately simplifies the Phase 02 deployment proposal. The shared owner can read hashes and bypass service checks, triggers and audit controls with independent SQL. The database cannot prove which employee is behind a shared login. Application roles protect application calls only. Keep local credentials private. Before deployment to untrusted clients, separate setup from restricted runtime access and move authentication and privileged writes behind a trusted service. See [PostgreSQL privileges](https://www.postgresql.org/docs/17/ddl-priv.html).

## Data access and consistency

- Read `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` and `TEST_DB_NAME` from the environment. An ignored local `.env` may supply missing values. Fail closed on empty credentials, unexpected target or identical names. Never print the configuration.
- Use only PostgreSQL 17 on `localhost:5433`. Development selects `car_rental_dev`. Test code explicitly selects `car_rental_test` and never falls back. Check configured target before connecting and verify server major version, port and current database before setup, fixtures or writes. Abort on mismatch. Keep PostgreSQL 14 out of discovery and execution.
- Use Psycopg 3 placeholders and a separate parameter sequence. Choose dynamic sort keys from a fixed allowlist of handwritten statements. Never build statements from user text. Use reviewed psql files for DDL. Versioned changes run once in order under a migration lock. Any failure stops the script and rolls back its version.
- Start a short transaction per use case. The service controls successful completion and rollback through the database context. Repositories use its connection. Close it on every exit. Use a single query or a consistent read snapshot for a multi-query report. Do not reuse a stale search snapshot when saving.
- Dashboard and Fleet use PostgreSQL Repeatable Read for their multi-query displays. The shared actor lock still applies. All mutation paths use Read Committed with fresh statements after locks. A concurrent-change error requires a refresh before retrying.

| Service operation | Atomic work and lock order after authorization |
|---|---|
| Reserve, cancel, schedule or complete maintenance | Lock car, then existing child if any. Recheck state in a new statement and write one transition. |
| Pick up | Lock car, reservation and selected catalog rows. Recheck conflicts, mark converted, create rental and price snapshots, update mileage. |
| Return | Lock car and rental, verify original branch, nondecreasing mileage and open status, compute from frozen prices, close rental and update car. |
| Receive payment | Lock rental, reconcile request ID first, then validate balance and insert only a new receipt. |
| Manage accounts | Serialize account changes before actor and target row locks. Apply changes together with audit. |

The [scheduling protocol](DATABASE_DESIGN.md#cross-table-scheduling-protocol) specifies intervals, late returns and concurrent outcomes. Use Decimal and ROUND_HALF_UP to two places for TRY. See the [approved rules](DESIGN_DECISIONS.md). Keep SQL and Python calculations consistent with A3. Validate invariants spanning rows inside the transaction, with database constraints as a second check.

## Error handling

The current implementation converts Psycopg errors to safe messages at the connection boundary. Session checks, validation errors and access denials are handled by services. Successful account mutations are audited in the same transaction. Rejected signed-in mutation attempts are logged separately. The following guidance covers later operations.

Map known constraint names and Psycopg error classes to typed errors at the database boundary. Services distinguish invalid input, stale state, access denied, scheduling conflict, duplicate payment and infrastructure failure. Show a focused response in the UI, such as refreshing availability after a lost race. Hide database diagnostics from users. Include a safe correlation ID and operation name in diagnostic logs.

Roll back before surfacing an error. Bound lock waits. Retry deadlocks or serialization failures only for an entire safe, repeatable operation, with a fresh transaction and bounded attempts. When commit status is unknown, reconcile the request ID or reload the affected record before repeating a write. Never blindly retry a payment. Test failure after the first write of each multi-step use case.
