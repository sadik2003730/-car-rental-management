# Proposed PostgreSQL 17 design

Phase 01 design only. No schema has been applied. The [requirements](REQUIREMENTS.md) define the source IDs and assumptions A1–A7. The proposal's ten domain tables plus two administration tables and one migration ledger give **13 tables**. Views, indexes and identity sequences are excluded. Use a checked role column for the two fixed roles. Add a separate role catalog only if roles become configurable.

## Reading the catalog

Each table has the indicated primary key (PK). Except for the bridge and ledger, `id` means `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY`. References (→) are bigint foreign keys to the named table's id unless specified. Use immediate foreign keys with restrictive deletion and immutable keys. All columns are required except those marked `?`. UQ means unique. Use trimmed nonblank text for required strings, normalized identifiers for uniqueness and timezone-aware timestamps (`timestamptz`). Use `numeric(12,2)` for money with finite, nonnegative values and reject NaN explicitly. Bind Python Decimal values. Each bullet describes proposed constraints as well as fields.

## Fleet and customers · OPS-01, OPS-02, ENG-03

1. **branches** — `id`, `code text UQ`, `name text`, `address text`, `phone text?`. Code is stable for branch searches.
2. **car_models** — `id`, `make text`, `model_name text`, `model_year smallint`, `daily_rate numeric(12,2)`. UQ (make, model_name, model_year), four-digit year and positive rate. Each model has many cars.
3. **cars** — `id`, `branch_id → branches`, `model_id → car_models`, `plate text UQ`, `mileage_km integer`, `is_active boolean DEFAULT true`. Mileage ≥ 0. One current branch and model per car. Reject mileage decreases and model changes after use. Lock before deactivation or transfer. Reject changes that would strand live bookings, rentals or maintenance. Retain referenced vehicles and deactivate them when eligible.
4. **customers** — `id`, `full_name text`, `phone text`, `email text?`, `license_number text UQ`, `license_expires_on date`. Keep identifiers as text to retain leading zeros. Use fictional data in tests and demonstrations.

## Scheduling and rentals · OPS-03–05, OPS-08, ENG-04

5. **reservations** — `id`, `car_id → cars`, `customer_id → customers`, `branch_id → branches`, `starts_at timestamptz`, `ends_at timestamptz`, `status text`, `created_at timestamptz DEFAULT now()`, `cancelled_at timestamptz?`. Check starts_at < ends_at, status in {confirmed, cancelled, converted} and cancellation timestamp present exactly when cancelled, at or after creation. UQ (id, car_id) supports the composite rental FK. Snapshot the pickup branch under lock so later transfers preserve branch counts. One customer and one car can each have many reservations.
6. **rentals** — `id`, `reservation_id bigint UQ`, `car_id → cars`, `picked_up_at timestamptz`, `due_at timestamptz`, `returned_at timestamptz?`, `pickup_km integer`, `return_km integer?`, `daily_rate numeric(12,2)`, `billed_days integer?`, `base_charge numeric(12,2)?`, `total_charge numeric(12,2)?`. FK (reservation_id, car_id) → reservations(id, car_id) binds the car to its booking. One reservation has zero or one rental. Obtain customer and historical branch through that reservation. Check pickup < due, pickup_km ≥ 0 and rate > 0. An open rental has all five nullable return and billing fields null. Otherwise require all five, return after pickup, return_km > pickup_km, billed_days ≥ 1, base_charge = billed_days × daily_rate and total_charge ≥ base_charge. Use explicit null checks in both branches. The return service verifies the aggregate including extras. **Omit** `internal_notes` from the baseline. DDL-02 adds `internal_notes text?` later.
7. **maintenance_records** — `id`, `car_id → cars`, `starts_at timestamptz`, `ends_at timestamptz`, `description text`, `completed_at timestamptz?`, `completion_notes text?`. Check start < end and completion, if present, at or after start. Null completion means scheduled or in progress. Retain one history per car ordered by start.

## Prices and receipts · OPS-06–07, ENG-05

8. **extras** — `id`, `name text UQ`, `unit_price numeric(12,2)`, `is_active boolean DEFAULT true`. Retire used services by deactivation.
9. **rental_extras** — `rental_id → rentals`, `extra_id → extras`, `quantity integer`, `unit_price numeric(12,2)`. Composite PK (rental_id, extra_id) implements many-to-many selection. Quantity > 0. Store the selected price independently of the catalog.
10. **payments** — `id`, `rental_id → rentals`, `paid_at timestamptz DEFAULT now()`, `amount numeric(12,2)`, `method text`, `recorded_by → users`, `request_id uuid UQ`. Amount > 0. One rental can have many receipts. A stable request ID prevents duplicate recording on resubmission. Verify that a repeated request matches the original amount and rental.

Under A3, copy the model rate and selected extra prices at pickup in the same transaction. Read selected catalog rows under shared locks in stable order. Freeze selections and snapshots for that rental. At return, round elapsed seconds up to whole 24-hour periods, minimum one. Compute base plus the sum of quantity × captured price, quantize to cents with Decimal ROUND_HALF_UP and persist the final breakdown. Never recalculate from current catalog prices. Lock the rental before summing previous payments in a fresh statement. Accept only a positive amount ≤ final total minus posted receipts. Do not store a mutable balance.

## Administration and setup · AR-001, SEC-01–05, DDL-01–02

11. **users** — `id`, `username text UQ`, `display_name text`, `password_hash text`, `role text`, `is_active boolean DEFAULT true`, `created_at timestamptz DEFAULT now()`, `updated_at timestamptz DEFAULT now()`. Store canonical lowercase usernames with a check for trimmed lowercase form. Check role in {Admin, Staff}, updated_at ≥ created_at and encoded Argon2id format prefix. The library validates the full encoding. Preserve identities by deactivation. No default password or initial account in DDL.
12. **admin_audit_log** — `id`, `actor_id → users?`, `target_user_id → users?`, `action text`, `outcome text`, `occurred_at timestamptz DEFAULT now()`, `old_role text?`, `new_role text?`, `old_active boolean?`, `new_active boolean?`, `schema_version integer?`. Check outcome in {success, denied, failed}, roles when present in {Admin, Staff} and positive version when present. Require an actor except for initial setup or bootstrap. Require a target for successful account changes and a version for schema actions. Use controlled action names such as bootstrap, create_user, edit_user, set_active, set_role, setup and upgrade. Keep failed upgrade attempts independent of the ledger FK so they can reference an unapplied version. Never store raw request bodies, passwords, hashes or connection strings. Append only, with no ordinary application UPDATE or DELETE rights.
13. **schema_migrations** — `version integer PK`, `name text UQ`, `applied_at timestamptz DEFAULT now()`, `applied_by → users?`. Positive, ordered versions. Only initial setup can lack an application actor. The ledger and success audit entry commit with each script. Create users before dependent tables. This table tracks the setup baseline and later upgrades, independently of Git.

No table stores application sessions. The [architecture](ARCHITECTURE.md) defines bootstrap, active Admin protection and permission checks. Separate user accounts from customers and from the PostgreSQL login.

## Index and reporting plan

PK and UQ indexes cover exact lookups including reservation conversion, normalized license and plate searches. Add the following B-tree indexes where those keys do not already cover the access path. Review with representative synthetic data and EXPLAIN in the test database.

| Relation | Index keys and predicate | Use |
|---|---|---|
| branches, cars | branches(name), cars(branch_id, is_active), cars(model_id) | Branch, fleet and model lookups |
| reservations | (car_id, starts_at, ends_at) where status = 'confirmed', (customer_id, starts_at), (branch_id, starts_at) | Conflict scan, histories and branch activity |
| rentals | UNIQUE (car_id) where returned_at IS NULL, (due_at) where returned_at IS NULL, (picked_up_at) | One open rental per car, overdue list and pickup periods |
| maintenance_records | (car_id, starts_at), (car_id, ends_at) where completed_at IS NULL | History and unresolved work |
| rental_extras, payments | rental_extras(extra_id), payments(rental_id, paid_at), payments(paid_at), payments(recorded_by) | Reverse links, receipts and monthly totals |
| users, admin_audit_log | users(role) where is_active, admin_audit_log(actor_id, occurred_at), admin_audit_log(target_user_id, occurred_at), admin_audit_log(occurred_at) | Active Admin checks and audit history |
| schema_migrations | (applied_by) | Operator history |

Create five baseline views. Under A4, `monthly_revenue` sums receipts by local month, `popular_models` counts pickups by model, `overdue_rentals` selects open rentals past due, `rental_balances` left joins per-rental payment totals to final charges, and `branch_activity` counts pickups per historical branch by local month. Filter positive balances for REP-04. Coalesce missing payments to zero. Aggregate payments and extras separately to avoid multiplying receipts by the number of extras. Use explicit column lists so the notes upgrade leaves views stable.

## Cross-table scheduling protocol

All writers, including imports, must follow this protocol. A uniqueness constraint on reservations alone cannot prevent a maintenance or rental conflict. Use [PostgreSQL row locks](https://www.postgresql.org/docs/17/explicit-locking.html) and [Read Committed statement snapshots](https://www.postgresql.org/docs/17/transaction-iso.html).

1. Treat search as advisory. For requested [start, end), require start < end. An existing interval overlaps when `existing_start < end AND start < existing_end`. Use the same predicate in search and save.
2. Within one Read Committed transaction authorize the actor, lock affected cars with `SELECT ... FOR UPDATE` in ascending ID order, then lock the relevant reservation, rental or maintenance row. If a parent key was looked up earlier, verify it again. Never rely on locking only matching bookings, since there may be none.
3. **After** the lock returns, issue a separate statement to recheck branch, activity and blockers. Scan confirmed bookings, open rentals from pickup to due, and unfinished maintenance from start to end. For open items past their end, extend blocking indefinitely until release (A6). Reject backdated allocations. A pickup also requires no other open rental, even if its expected period has elapsed.
4. For pickup, lock and verify the confirmed reservation. Check the actual pickup-to-due interval, excluding only that reservation, and validate mileage against the car. Convert status, create the rental and snapshots and update mileage atomically. A cancelled or converted booking cannot convert again. Only a confirmed booking can cancel. Maintenance scheduling competes for the same lock and checks all three sets.
5. For return or completion, verify the item is still open. Record actual times even if delayed, close the item, and update mileage and charges together for returns. Never release a vehicle early on the strength of a planned end alone when an item is overdue. Surface delayed handovers to staff before another pickup. Commit once or roll back everything.

With two concurrent saves for the same car, the second waits, then sees the first commit and rejects an overlap. If the first rolls back, the second may proceed. Different cars remain independent. Test both outcomes with separate connections. Direct SQL outside the protocol is a residual risk. Restrict write access to trusted operators and application paths and review database-side enforcement before supporting other writers.
