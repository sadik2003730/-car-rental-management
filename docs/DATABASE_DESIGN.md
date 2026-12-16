# PostgreSQL 17 database design

**Phase 02 baseline** · 10 business tables, 2 administration tables and 1 migration ledger. Baseline v1 is installed on the two local targets. See the [SQL entry point](../sql/baseline.sql). The scheduling and settlement protocols below are contracts for future operational services. Current database checks cover row integrity, insert-time scheduling conflicts, conversion, open rentals, payment limits and protected history. The [relational schema](RELATIONAL_SCHEMA.md) is the column, key, nullability and CHECK specification. The [decision record](DESIGN_DECISIONS.md) resolves A1–A7. See the [editable ER model](ER_DIAGRAM.drawio) and [SVG rendering](ER_DIAGRAM.svg).

![Thirteen tables and their relationships](ER_DIAGRAM.svg)

## Normalization review

Use atomic values and one fact per row. Candidate keys below supplement the primary keys. In the logical model every non-key fact depends on a whole candidate key. Historical prices describe the transaction at the time of agreement. They cannot be recovered from the current catalog.

| Relations | Dependencies and rationale |
|---|---|
| branches, car_models, cars | Code, (make, model_name, model_year) and plate respectively identify a row. Cars reference the branch and model without duplicating their descriptive attributes. mileage_km records current odometer state, including possible non-rental movement. |
| customers, extras, users | License number, extra name and canonical username respectively identify a row. Role has only two fixed values. Permission policy stays in services. |
| reservations | The selected vehicle, customer, period and original branch depend on the booking. A later vehicle transfer cannot change that historical branch. (id, car_id) is a redundant unique superkey required by the composite FK. |
| rentals | id and reservation_id are both candidate keys. car_id is determined by a candidate key and constrained to the reserved car. Its deliberate repetition enables the one-open-rental index. due_at and daily_rate capture the agreed deadline and price at pickup. total_charge is the frozen settlement across the whole rental and its lines. Derive billed days and base amount when needed, avoiding stored non-key calculations. |
| rental_extras | Quantity and the agreed unit price depend on the entire (rental_id, extra_id) pair. The current catalog price depends on extra_id alone and lives in extras. |
| payments | request_id is an alternate key. Store each receipt once. Paid amounts and balances are aggregates. |
| admin_audit_log, schema_migrations | Event facts depend on the audit ID. Old and new states describe the event, independent of a user's later role. Migration name and version identify the same applied script. |

This is a 3NF review of functional dependencies. Cross-table redundancy still needs enforcement. In particular, the conversion status and rental must agree at commit, price snapshots and history must remain immutable, and the final total must equal the settlement calculation. Row CHECKs alone cannot prove those facts.

## Cross-table scheduling protocol

OPS-01 and OPS-03–08, ENG-03–05. Require every writer, including synthetic imports, to follow the same protocol. Use [Read Committed statement snapshots](https://www.postgresql.org/docs/17/transaction-iso.html) and [row locks](https://www.postgresql.org/docs/17/explicit-locking.html).

1. Treat search results as advisory. Use [start, end) with start < end. Overlap means `existing_start < end AND start < existing_end`. Test confirmed reservations, open rentals from pickup to due and unfinished maintenance from start to end. Cancelled or converted reservations, closed rentals and completed work no longer hold future time.
2. In one transaction reauthorize the session, then lock affected cars by ascending ID with `SELECT ... FOR UPDATE`. Lock dependent reservations by ID, then the rental or maintenance row and finally selected catalog rows in consistent order where needed. Revalidate previously read identifiers. Lock the car even when no conflicting child row exists.
3. After acquiring locks, run a **new statement** to read current activity, branch, schedule, odometer and blockers. Sample actual time after waiting. Refuse inactive cars and backdated new allocations. Do not perform the conflict scan using the lock statement's old snapshot. An open rental at or beyond due, or unresolved maintenance at or beyond its scheduled end, prevents **all** new allocations until release. At an adjacent handover the prior physical custody must have ended before pickup.
4. Change state only through the guarded operations below. Check the expected old state and affected row count. Recheck cross-table invariants before commit. On any failed step roll back all writes. No waiting for operator input under locks.

### State transitions

| Action | Preconditions and atomic effect |
|---|---|
| Reserve | Validate the interval and branch against the active car, recheck all blockers, insert confirmed with its branch snapshot. Never silently change the assigned car. |
| Cancel | Only confirmed → cancelled. Set cancelled_at, clear review_required and release the booking. No rental may exist. |
| Pick up | Only confirmed → converted. Require the booked car and branch, no review flag, no other open rental and a valid remaining booking interval. Use actual pickup and the reserved end as due. Recheck overlap excluding only this booking. Require pickup_km ≥ current car mileage. Freeze the rate and lines, create exactly one open rental and update the car together. |
| Return | Only open → returned. Compare the supplied return branch with the immutable pickup branch through the reservation. Reject a mismatch. Require a later return instant and return_km ≥ pickup_km and ≥ current mileage. Record return, final TRY amount, any affected flags and odometer in the same transaction. Leave no partially closed row. |
| Maintain | Insert an unfinished interval only after the same conflict check. Complete it once, recording actual time and any affected flags. Completion may be late. No reopening. |
| Transfer or deactivate | Reject while confirmed bookings, open rentals or unresolved maintenance exist. After use preserve the model identity. Prevent independent mileage edits during a rental. |

Cancellation and conversion are terminal for the reservation. A deferred consistency check at commit must enforce converted if and only if exactly one linked rental exists. Check both sides of a change. Immediate FK and uniqueness constraints guard identity and multiplicity. Restrict transitions via approved service operations and reject direct updates or deletes to history. CHECKs validate the resulting row shape, while transition guards compare old and new states. Never reopen settlement to change prices or lines.

### Delay handling

During an overrun, show confirmed reservations for that car whose windows overlap the delay [scheduled end, release) with an unknown release treated as unbounded. Derive this warning on every affected list and pickup check, even in the absence of a background job. At release, while still holding the car lock, persist `review_required` for confirmed bookings affected by the actual overrun, including expired ones. A start exactly at release is unaffected. Do not discard a valid late return or completion because of a downstream conflict.

A flagged reservation retains its interval and cannot convert automatically. Staff must recheck under the same lock and explicitly clear the flag if the booked interval is still usable and safe, or cancel and separately rebook. Expired bookings must be cancelled to resolve them. No automatic substitution, silent time shift or double allocation.

## Settlement and payment protocol

OPS-05–07 and ENG-05. At pickup read the model and active selected extras under shared locks in key order. Freeze the model daily rate, quantities and unit prices. A later catalog change cannot change the quote. Use exact elapsed time between instants, including subsecond precision. Compute started days with integer duration arithmetic, avoiding binary floats.

- Days = max(1, ceiling(elapsed / 24 hours)). Exactly 24 hours costs one day. Any positive amount beyond it starts day two.
- At pickup, verify that the charge through the scheduled deadline including selected extras fits NUMERIC(12,2). This check prevents opening a rental that cannot settle on time. Recalculate from actual elapsed time at return. Never cap the total if a delay pushes it over the limit.
- Base = days × rental daily rate. Extras = sum of quantity × frozen unit price, once per line. Empty sum is zero. Total = base + extras, quantized to TRY 0.01 with Decimal ROUND_HALF_UP. Validate finite inputs and precision before binding. A late return can add elapsed days but has no separate penalty.
- Only returned rentals accept receipts. Reject nonpositive and out-of-range amounts, deposits, refunds and payments above the remaining balance. Never persist a separate running balance.

For each payment intent generate one UUID before submission and retain it across retries. Reauthorize, lock the rental and use a fresh statement to look up the global request_id **before** checking the remaining balance. If rental, normalized amount, method and recorder match, return the original receipt even if fully paid. Reject reuse with a different payload. Server-generated paid_at is not part of the retry payload.

For a new key verify closure, sum committed receipts in a fresh statement and validate against total_charge. Insert the immutable receipt with server time and recorder. The unique request_id is the final guard if the same key races across different rentals. On a uniqueness race roll back, reauthorize and fetch the winning receipt in a new transaction for the same comparison. On uncertain commit reconcile by key before retry. Distinct keys on one rental serialize behind the rental lock.

## Administration and audit integrity

AR-001 and SEC-01–05. Use the [role and privilege design](ARCHITECTURE.md#database-ownership-and-least-privilege). For all account changes and bootstrap acquire the same transaction-scoped advisory lock **before** user row locks. Lock actor and target in ascending ID order. In a fresh statement verify actor, target, expected state and the post-change count of active Admins. Refuse a transition leaving fewer than one. Bootstrap alone may start with an empty users table. Once any account exists, a disabled population cannot reopen bootstrap.

Restrict account mutations and success audit insertion to the same guarded operation. Derive actor from the authenticated session and old/new values from actual rows. Failure of the event write aborts the mutation. Denied or failed operations use a separate short transaction after rollback. Signal logging failures to the operator. Use the event matrix in the schema. No raw secrets or arbitrary payloads. Reject changes, deletion and truncation of audit rows by runtime roles. Account deletion is forbidden.

Serialize setup and upgrades on a dedicated migration lock, check target, version order and actor again inside the operation. Ledger, DDL and success audit commit together. Only initial setup lacks an application actor. Keep `rentals.internal_notes` exclusively for the later DDL-02 ALTER TABLE migration. Failed versions leave no ledger row. Database owners remain trusted and could alter local evidence. Independent protected exports are a possible later safeguard.

## Index coverage

PK and UQ constraints provide indexes for candidate keys, the composite reservation target and payment retries. Add the B-tree access paths below. Full leading FK keys support historical joins and restrictive parent checks even when a partial index excludes closed rows.

| Table | Additional keys and predicates | Purpose |
|---|---|---|
| branches | (name) | Name lookup |
| cars | (branch_id, is_active), (model_id) | Fleet and model references |
| reservations | (car_id, starts_at, ends_at), (customer_id, starts_at), (branch_id, starts_at), (starts_at) where review_required | All car history and overlap candidates, customer and branch history, staff queue |
| rentals | (car_id), UNIQUE (car_id) where returned_at IS NULL, (due_at) where returned_at IS NULL, (picked_up_at) | Full history, one open rental per car, overdue and pickup reports. Unique reservation_id covers composite FK lookup. |
| maintenance_records | (car_id, starts_at), (car_id, ends_at) where completed_at IS NULL | History and unresolved work |
| rental_extras | (extra_id) | Reverse lookup. Composite PK begins with rental_id. |
| payments | (rental_id, paid_at), (paid_at), (recorded_by) | Receipt sums, month and actor |
| users | (role) where is_active | Active Admin count |
| admin_audit_log | (actor_id, occurred_at), (target_user_id, occurred_at), (occurred_at) | Both user references and time range |
| schema_migrations | (applied_by) | Operator history |

No extra index is required initially for customers, car_models or extras beyond their keys. A B-tree narrows candidate intervals but cannot enforce cross-table exclusion. Assess selectivity and write costs with representative synthetic data and EXPLAIN in the isolated test database in later phases.

## Reporting views

REP-01–05. Use explicit column lists. `monthly_revenue` sums posted receipts by Europe/Istanbul payment month. `popular_models` counts pickups, including open rentals, grouped by model. `overdue_rentals` lists unreturned rentals once due. `rental_balances` left joins returned rentals to prior receipt sums, treating missing receipts as zero and filtering positive balances for REP-04. `branch_activity` groups pickups by historical booking branch and local pickup month. Aggregate extras and receipts separately before joining to prevent multiplication. These five views are outside the table count.
