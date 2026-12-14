# Relational schema · PostgreSQL 17

Phase 02 baseline · 13 relations · 87 columns · 15 foreign keys. [Editable diagrams.net model](ER_DIAGRAM.drawio) · [SVG](ER_DIAGRAM.svg) · [Transaction and index design](DATABASE_DESIGN.md)

This catalog defines stored fields. Every column is **NOT NULL** unless its type ends in `?`. PK marks all parts of the primary key, UQ a single-column unique constraint, FK a foreign key and FK² participation in two FKs. All `id` primary keys are generated-always bigint identities. The bridge and version ledger have explicit keys. Only the defaults below are implicit. All references are immediate with ON UPDATE RESTRICT and ON DELETE RESTRICT. Keys and history are immutable. Delete only unreferenced master data. Never cascade deletes into history.

## Column conventions

- Require finite timestamps and dates. Use timezone-aware instants with Europe/Istanbul for input and reporting. Give created_at, updated_at, paid_at, occurred_at and applied_at server time defaults. Maintain updated_at on each change. Capture business event times after waits. Reject implausible future actual events in the service.
- Trim strings, reject blank required values and normalize empty optional input to NULL. Canonicalize unique identifiers consistently before persistence. Store branch codes, plates and license numbers in trimmed uppercase form and usernames in trimmed lowercase. Check canonical form in the database. Retain leading zeros. Names and model components use trimmed, case-sensitive comparisons.
- All monetary amounts are TRY. Require finite Decimal input and quantize with ROUND_HALF_UP before binding. For numeric(12,2), enforce both lower and upper bounds, at most 9999999999.99, explicitly excluding NaN and both infinities. The lower bound is zero for extra prices and strictly positive for rates, payments and final charges. Never silently clamp overflow. Reconcile oversized totals before closing a rental.
- A PostgreSQL CHECK accepts UNKNOWN. Pair every required value with NOT NULL. Use explicit IS NULL / IS NOT NULL branches for optional groups. Cross-row sums, transitions and references to the clock belong to the [write protocol](DATABASE_DESIGN.md), outside row checks. See [PostgreSQL constraints](https://www.postgresql.org/docs/17/ddl-constraints.html) and [numeric types](https://www.postgresql.org/docs/17/datatype-numeric.html).

## Relations

### car_models

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| make | text | — |
| model_name | text | — |
| model_year | smallint | — |
| daily_rate | numeric(12,2) | — |

UNIQUE (make, model_name, model_year). Year between 1000 and 9999. Rate > 0. Preserve model identity for pickup reports.

### cars

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| branch_id | bigint | FK |
| model_id | bigint | FK |
| plate | text | UQ |
| mileage_km | integer | — |
| is_active | boolean | — |

Mileage ≥ 0. is_active defaults to true. Reject mileage regression and model reassignment after use. Only allow a transfer or deactivation without live commitments.

### maintenance_records

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| car_id | bigint | FK |
| starts_at | timestamptz | — |
| ends_at | timestamptz | — |
| description | text | — |
| completed_at | timestamptz? | — |
| completion_notes | text? | — |

starts_at < ends_at. If completed_at is NULL, completion_notes must be NULL. Otherwise require completed_at ≥ starts_at. Completion is terminal.

### extras

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| name | text | UQ |
| unit_price | numeric(12,2) | — |
| is_active | boolean | — |

Nonnegative catalog price. is_active defaults to true. Retire referenced extras without losing selections.

### branches

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| code | text | UQ |
| name | text | — |
| address | text | — |
| phone | text? | — |

Stable unique code. Keep branch identities referenced by cars or historical reservations.

### reservations

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| car_id | bigint | FK |
| customer_id | bigint | FK |
| branch_id | bigint | FK |
| starts_at | timestamptz | — |
| ends_at | timestamptz | — |
| status | text | — |
| created_at | timestamptz | — |
| cancelled_at | timestamptz? | — |
| review_required | boolean | — |

UNIQUE (id, car_id) supplies the exact composite FK target. created_at ≤ starts_at < ends_at. status defaults to confirmed and admits only confirmed, cancelled or converted. Cancelled requires a non-null cancelled_at ≥ created_at. Other states require NULL. review_required defaults to false and may be true only for confirmed rows. Snapshot the branch at booking and verify it at pickup and return.

### rentals

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| reservation_id | bigint | FK+UQ |
| car_id | bigint | FK² |
| picked_up_at | timestamptz | — |
| due_at | timestamptz | — |
| returned_at | timestamptz? | — |
| pickup_km | integer | — |
| return_km | integer? | — |
| daily_rate | numeric(12,2) | — |
| total_charge | numeric(12,2)? | — |

reservation_id is unique alone. pickup_km ≥ 0 and picked_up_at < due_at. The open state requires returned_at, return_km and total_charge all NULL. Closed requires all three explicitly non-null, returned_at > picked_up_at, return_km ≥ pickup_km and total_charge ≥ daily_rate. Equality of mileage is valid. The settlement protocol checks the exact total. No internal_notes column in this baseline.

### rental_extras

| Attribute | PostgreSQL type | Key |
|---|---|---|
| rental_id | bigint | PK+FK |
| extra_id | bigint | PK+FK |
| quantity | integer | — |
| unit_price | numeric(12,2) | — |

PRIMARY KEY (rental_id, extra_id). quantity > 0. Snapshot a nonnegative per-unit price. Freeze all selected lines at pickup.

### customers

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| full_name | text | — |
| phone | text | — |
| email | text? | — |
| license_number | text | UQ |
| license_expires_on | date | — |

License number is unique within the company. Keep the expiry date finite. Expiry relative to the current date is time-dependent and cannot be a permanent row invariant.

### payments

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| rental_id | bigint | FK |
| paid_at | timestamptz | — |
| amount | numeric(12,2) | — |
| method | text | — |
| recorded_by | bigint | FK |
| request_id | uuid | UQ |

amount > 0. Globally unique request_id, stable across retries. Require a closed rental and an authorized recorder. Reject overpayment. Receipts are append-only.

### admin_audit_log

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| actor_id | bigint? | FK |
| target_user_id | bigint? | FK |
| action | text | — |
| outcome | text | — |
| occurred_at | timestamptz | — |
| old_role | text? | — |
| new_role | text? | — |
| old_active | boolean? | — |
| new_active | boolean? | — |
| schema_version | integer? | — |

Use the event matrix below. Optional roles, when present, must be Admin or Staff. schema_version is positive when present. No FK to the ledger because an unsuccessful attempt can reference an unapplied version.

### users

| Attribute | PostgreSQL type | Key |
|---|---|---|
| id | bigint | PK |
| username | text | UQ |
| display_name | text | — |
| password_hash | text | — |
| role | text | — |
| is_active | boolean | — |
| created_at | timestamptz | — |
| updated_at | timestamptz | — |

role is exactly Admin or Staff. is_active defaults to true. updated_at ≥ created_at. Check the Argon2id encoding prefix and validate the encoding in the hashing library. No credential default. Deactivate accounts instead of deleting them.

### schema_migrations

| Attribute | PostgreSQL type | Key |
|---|---|---|
| version | integer | PK |
| name | text | UQ |
| applied_at | timestamptz | — |
| applied_by | bigint? | FK |

version ≥ 1. Version 1 is the baseline and requires applied_by IS NULL. Every later version requires applied_by IS NOT NULL. Serialize and verify the next sequential version under the migration lock. Append only.

## Foreign keys and cardinalities

The last two columns count the rows at the named end for one row at the other end. Minimum zero on the child side permits an unused parent. Nullable references have action-specific conditions below.

| Child | Columns | Parent | Referenced columns | Parents per child | Children per parent |
|---|---|---|---|---|---|
| cars | model_id | car_models | id | 1 | 0..* |
| cars | branch_id | branches | id | 1 | 0..* |
| maintenance_records | car_id | cars | id | 1 | 0..* |
| reservations | car_id | cars | id | 1 | 0..* |
| rentals | car_id | cars | id | 1 | 0..* |
| reservations | branch_id | branches | id | 1 | 0..* |
| reservations | customer_id | customers | id | 1 | 0..* |
| rentals | reservation_id, car_id | reservations | id, car_id | 1 | 0..1 |
| rental_extras | rental_id | rentals | id | 1 | 0..* |
| rental_extras | extra_id | extras | id | 1 | 0..* |
| payments | rental_id | rentals | id | 1 | 0..* |
| payments | recorded_by | users | id | 1 | 0..* |
| admin_audit_log | actor_id | users | id | 0..1 | 0..* |
| admin_audit_log | target_user_id | users | id | 0..1 | 0..* |
| schema_migrations | applied_by | users | id | 0..1 | 0..* |

The two rental references share car_id. The composite key forces the exact reserved vehicle. The unique reservation_id allows zero or one rental per reservation. Conversion makes that count exactly one, cancellation leaves zero. The bridge yields zero or more extras per rental and zero or more rentals per extra.

## Audit event matrix

Restrict action to the rows below and outcome to success, denied or failed. Use explicit non-null checks before comparing values. Every unlisted optional field must be NULL. The actor is the authenticated user for all actions except setup and bootstrap, which require a NULL actor. A successful account change requires the target FK. For denial or failure keep a target only if known and valid, omit all before/after values and keep the attempted version for schema actions.

| Action | Required on success |
|---|---|
| setup | schema_version = 1, no target |
| upgrade | schema_version > 1, no target |
| bootstrap | target_user_id, new_role = Admin and new_active = true |
| create_user | target_user_id, new_role and new_active |
| edit_user | target_user_id, no free-form payload |
| set_role | target_user_id and distinct old_role and new_role |
| set_active | target_user_id and distinct old_active and new_active |

Only setup and upgrade carry a version. Check the affected user values against the actual transition in the restricted writer. No role or activation action can be disguised as edit_user. A failed setup before a usable schema exists goes to sanitized operator diagnostics.

## Version 2 · Rental notes

The separate [DDL-02 migration](../sql/migrations/002_rental_notes.sql) adds nullable `rentals.internal_notes` of type text without a default or backfill. Version 2 has 88 columns across the same 13 tables. Both diagrams and baseline DDL still describe v1. The five views are unchanged. Open rentals allow notes updates. The existing history trigger protects closed rentals.
