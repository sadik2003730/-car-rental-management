# Design decisions · Phase 02

The supervisor approved Phase 01. The approved business rules below supersede the open assumptions in the historical [Phase 01 report](PHASE_01_REPORT.md). The [requirements register](REQUIREMENTS.md) links each decision to its source workflows. Technical choices and future tests are recorded separately.

## Approved rules

| ID | Decision | Boundary example |
|---|---|---|
| A1 | Use Europe/Istanbul and [start, end). Adjacent reservations are allowed. | 09:00–11:00 and 11:00–12:00 fit. Starting the second at 10:59 conflicts. Reject empty intervals. |
| A2 | Reserve a specific vehicle. Require that reservation at pickup and return at the original pickup branch. | A matching model with a different car ID cannot substitute. Reject a return at another branch. |
| A3 | Charge TRY for every started 24 hours, minimum one day. Charge each selected extra once per quantity. Use Decimal and ROUND_HALF_UP to two places. Allow partial payments after return. Exclude deposits, refunds and separate late penalties. | At TRY 900.00 per day plus two units at 75.00, 24 hours costs 1050.00 and 24 hours plus one second costs 1950.00. A value of 1.005 rounds to 1.01. |
| A4 | Recognize revenue by payment month and model popularity by pickup count. | A January pickup paid in February contributes one January pickup and February revenue. Split receipts belong to their own months. |
| A5 | Admin inherits Staff operations. Staff cannot manage users, roles, audit logs or upgrades. | Deny a direct Staff service request even when a caller bypasses the UI. |
| A6 | Overdue rentals and unresolved overdue maintenance block new allocations. Flag affected reservations for manual staff resolution. | A vehicle due at 11:00 returned at 12:30 affects an 11:00 booking. An existing 12:30 booking is adjacent to the actual return. |
| A7 | Return mileage ≥ pickup mileage. Zero-distance rentals are valid. | 42000 → 42000 is valid and still incurs the minimum rental charge. 42000 → 41999 fails. |

## Engineering decisions

- **Time and custody.** Store instants as timestamptz. Convert date-only input to local midnight. Use actual elapsed time for billing. Use the reserved end as the due instant and require pickup during the reserved interval. At the end boundary an unreleased car stays blocked. Actual return must be later than pickup. A7 permits equal odometers.
- **Vehicle identity.** Preserve the original branch on the reservation and prevent transfers while committed. Validate the actual return location against this snapshot. The composite rental FK prevents vehicle substitution. A partial unique index also enforces one open rental per car.
- **Delay resolution.** Use a live warning while overdue and persist review_required on affected confirmed reservations at release. Keep the booking until staff explicitly reconfirm or cancel. This avoids relying on a scheduler to perform an update at the deadline.
- **Settlement.** Snapshot rates and selected lines at pickup. Store the final total on return. Derive billed days, base amount and balance. Use one UUID per payment intent. Catalog edits cannot change past charges.
- **Reports.** Use the historical pickup branch, count open and closed pickups, show open due rentals and display outstanding returned balances. Allow both roles to read the five business reports across branches. Never expose administrative audit data through them.
- **Identity and integrity.** Enforce canonical unique identifiers as defined in the [schema](RELATIONAL_SCHEMA.md). Keep one active Admin after bootstrap. Maintain append-only audit events, no secrets in payloads and one controlled schema ledger. Keep the optional rental notes upgrade separate.
- **Separation of duties.** The application roles govern use cases. The combined Phase 03–04 request selected one trusted local database login. Separate privileges remain a deployment recommendation. See the [ownership plan](ARCHITECTURE.md#database-ownership-and-least-privilege). Named leads for shared components and recovery procedures remain operational decisions.

## Scenario review and acceptance evidence

These are design walkthroughs. Repeat them as automated tests using independent connections to the isolated test database when implementation is approved.

| Case | Review sequence | Required result |
|---|---|---|
| Cancellation | Two sessions target one confirmed booking. Cancellation locks the car first. Pickup waits and rereads. | Only cancellation succeeds. Clear the flag and release the interval. If pickup wins instead, cancellation fails and the rental remains. |
| Conversion | Two pickups race. Force a failure after changing status but before recording all selected extras. | Rollback leaves the booking confirmed, no rental or lines and unchanged mileage. On success a second pickup sees converted. One unique rental remains. |
| Delayed return | Return the A6 car at 12:30 with unchanged mileage. Repeat with overdue maintenance. | Block new allocations until release. Record actual completion. Keep the affected booking visible for staff. Do not auto-cancel. Reject wrong branch or decreased mileage without partial changes. |
| Concurrent booking | Two writers find an empty schedule. The first locks the car and commits. The second rescans after waiting. Repeat with maintenance and with the first writer rolling back. | Overlapping commits cannot both succeed. Rollback allows the waiting writer. Non-overlapping windows and different cars remain available. |
| Duplicate payment | For a 1050.00 total record 400.00 then 650.00. Retry the latter with its original UUID. Change the amount or rental with the same UUID. | Return the original receipt on an exact retry despite zero balance. Reject the conflicting payload. Two receipts and 0.00 outstanding. |
| Concurrent payment | Two new 700.00 payments compete for a 1050.00 total. | Serialize on the rental. One succeeds and the other exceeds the remaining 350.00. A simultaneous cross-rental UUID collision must be reconciled after rollback. |
| Concurrent administrators | Two initial operators bootstrap concurrently. Later two active Admins try to disable one another, then repeat with self-demotions. | Exactly one bootstrap succeeds. Serialize every account change, reread role and active count and preserve at least one active Admin. Never commit a mutation without its success event. |
| Invalid states | Attempt partial closure, absent required audit values, NaN, infinity, negative or zero payment, reopening or conversion after cancellation. | Reject with null-aware checks, finite bounds or transition guards. Restore prior state on failure. |

The [database design](DATABASE_DESIGN.md) specifies lock order, rollback behavior, normalization, report definitions and supporting indexes.
