# Desktop application architecture

This is a design for future phases. The current packages contain only initialization docstrings. See the [requirements and decisions](REQUIREMENTS.md) and [database contract](DATABASE_DESIGN.md).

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

A future composition root will construct configuration, connection factories, repository implementations and services, then supply services to the UI. Services depend on typed repository and transaction interfaces. A database context supplies repositories bound to one connection per use case. Lower layers never import the UI. Return typed records, not cursors or live connections. Keep blocking work off the Qt event thread and send results back through signals. Never share a transaction between workers or wait for a dialog while holding locks.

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

**Sign-in.** Use a reviewed Argon2id library such as `argon2-cffi` after approval, with a fresh random salt per password and an encoded hash containing its work parameters. Benchmark on the target machine against [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#argon2id). Verify through the library, rehash after successful login when parameters change and avoid exposing hash records outside the authentication path. Use generic failure messages for unknown, invalid or disabled accounts. Perform expensive verification outside long-lived transactions, then recheck the active flag and unchanged hash before issuing an in-memory session. Clear session state on logout.

**Authorization.** The service owns the session and resolves the actor ID from it. Ignore any role supplied by widgets. For each protected operation, reload the active account and current role, hold a shared row lock through protected mutations and deny inactive, missing or unauthorized actors. Refresh navigation when permissions change. Direct calls must fail under the same conditions as hidden actions. For account changes acquire the advisory lock before locking actor and target in ID order, reauthorize, and ensure at least one active Admin will remain. This handles concurrent demotions and deactivations. Never delete a referenced identity.

**Audit.** Write successful user and system changes with actor, target, action, safe before/after fields, time and outcome in the same transaction. Roll back changes on audit failure. After rollback record denied or failed administrative attempts in an independent short transaction where possible. Report audit unavailability through sanitized operator diagnostics. Never expose password hashes, license values, connection strings or raw SQL parameters in logs. For an upgrade, the authorized operator utility must use a reviewed script, verify the actor's current rights in the execution transaction and record the version and audit event before commit. A failed first installation may only have operator diagnostics if no schema exists.

## Database ownership and least privilege

The project identifies `car_rental_user` as the existing database owner. This is an ownership fact supplied for design review, not a runtime credential or a live catalog finding. No grants or role memberships were inspected or changed. The owner is a trusted administrative principal. Simply revoking grants from an owner is insufficient to remove its inherent power over owned objects. Database ownership and ownership of individual tables, schemas and functions must be checked separately. See [PostgreSQL privileges](https://www.postgresql.org/docs/17/ddl-priv.html).

For a small local deployment retain the existing owner for controlled provisioning only. Do not distribute its password or use it as the desktop login. In a later authorized setup, inventory actual owners, effective grants including PUBLIC and inherited memberships, and the ability to assume other roles for **each** database. Provision a dedicated application schema. Prefer a non-login schema/object owner and a separate operator allowed to assume that role only for reviewed setup and upgrades. If extra owner roles are unavailable, use the current owner solely from the controlled operator utility until separation is provisioned. Block normal runtime use of owner credentials.

| Principal | Intended privileges | Explicit limits |
|---|---|---|
| Provisioning or migration operator | Target-specific administrative connection, reviewed schema changes and bootstrap through the operator tool | Credentials supplied separately at execution time. No automatic upgrade at desktop startup. Admin approval alone cannot confer PostgreSQL privileges. |
| Runtime login per environment | CONNECT only to its target, USAGE on the application schema, approved read projections and EXECUTE on narrowly scoped authentication and operational routines | No object ownership, owner membership, DDL, role administration, blanket table rights, raw hash listing, ledger or audit access. No unrestricted writes to scheduling, payments or accounts. |
| Account administration operator | Separate restricted connection for approved Admin operations, specific user management routines and read-only audit projection | No arbitrary DDL, bootstrap, audit editing or direct account DML. Staff sessions cannot obtain this connection. |
| Non-login routine owners | Only the underlying table, column and identity sequence privileges each routine needs, including row-lock rights and append-only event writes | Never superuser. Separate audit append from audit review. No permission to change existing audit rows. |

Use explicit access lists for existing and future objects, including function EXECUTE. Remove unintended PUBLIC grants in the target scope after impact review. Protect writable schemas, qualify object names and pin privileged routine search paths to trusted schemas with pg_temp last. Grant only reviewed entry points in the same transaction that creates them. See [PostgreSQL function security](https://www.postgresql.org/docs/17/sql-createfunction.html). The service still owns authorization, validation, calculations and transaction scope. Repositories issue handwritten parameterized calls on its connection. Restricted routines enforce write invariants and necessary locked reads. A narrow sign-in lookup may return one encoded hash to the trusted verifier. Do not grant bulk access. Provide a dedicated path for denied event recording without allowing fabricated successes.

**Trust boundary.** Service actor checks do not establish an independent PostgreSQL identity on a shared desktop connection. An operator must supply separately held credentials for privileged work, never selected by an untrusted role string or bundled in the UI. For untrusted clients, move privileged operations and password verification behind a trusted service or use individually authenticated database identities before deployment. Owners can still override controls. Verify effective privileges with positive and negative tests in the test environment before release.

## Data access and consistency

- Read `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` and `TEST_DB_NAME` from the environment. An ignored local `.env` may supply missing values. Fail closed on empty credentials, unexpected target or identical names. Never print the configuration.
- Use only PostgreSQL 17 on `localhost:5433`. Development selects `car_rental_dev`. Test code explicitly selects `car_rental_test` and never falls back. Check configured target before connecting and verify server major version, port and current database before setup, fixtures or writes. Abort on mismatch. Keep PostgreSQL 14 out of discovery and execution.
- Use Psycopg 3 placeholders and a separate parameter sequence. Choose dynamic sort keys from a fixed allowlist of handwritten statements. Never build statements from user text. Use reviewed psql files for DDL. Versioned changes run once in order under a migration lock. Any failure stops the script and rolls back its version.
- Start a short transaction per use case. The service controls successful completion and rollback through the database context. Repositories use its connection. Close it on every exit. Use a single query or a consistent read snapshot for a multi-query report. Do not reuse a stale search snapshot when saving.

| Service operation | Atomic work and lock order after authorization |
|---|---|
| Reserve, cancel, schedule or complete maintenance | Lock car, then existing child if any. Recheck state in a new statement and write one transition. |
| Pick up | Lock car, reservation and selected catalog rows. Recheck conflicts, mark converted, create rental and price snapshots, update mileage. |
| Return | Lock car and rental, verify original branch, nondecreasing mileage and open status, compute from frozen prices, close rental and update car. |
| Receive payment | Lock rental, reconcile request ID first, then validate balance and insert only a new receipt. |
| Manage accounts | Serialize account changes before actor and target row locks. Apply changes together with audit. |

The [scheduling protocol](DATABASE_DESIGN.md#cross-table-scheduling-protocol) specifies intervals, late returns and concurrent outcomes. Use Decimal and ROUND_HALF_UP to two places for TRY. See the [approved rules](DESIGN_DECISIONS.md). Keep SQL and Python calculations consistent with A3. Validate invariants spanning rows inside the transaction, with database constraints as a second check.

## Error handling

Map known constraint names and Psycopg error classes to typed errors at the database boundary. Services distinguish invalid input, stale state, access denied, scheduling conflict, duplicate payment and infrastructure failure. Show a focused response in the UI, such as refreshing availability after a lost race. Hide database diagnostics from users. Include a safe correlation ID and operation name in diagnostic logs.

Roll back before surfacing an error. Bound lock waits. Retry deadlocks or serialization failures only for an entire safe, repeatable operation, with a fresh transaction and bounded attempts. When commit status is unknown, reconcile the request ID or reload the affected record before repeating a write. Never blindly retry a payment. Test failure after the first write of each multi-step use case.
