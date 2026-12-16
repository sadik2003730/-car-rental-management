# Phase 10 independent review and debugging

16 December 2026 · Windows PowerShell · Python 3.14.0 · PyQt6 6.12.1 · PostgreSQL 17.12

**77 tests passed, including 12 added in this phase.** The review identified one High, seven Medium and three Low findings. No Critical defect was confirmed. The highest-impact failure could leave a vehicle on an open rental even when returned on time.

The review covered the three-page [proposal](project-proposal.pdf), [AR-001](ADDITIONAL_REQUIREMENTS.md), [requirements](REQUIREMENTS.md), A1–A7, desktop entry points, UI, services, repositories, connection handling, operator scripts, SQL and tests. All live database work used the verified local PostgreSQL 17 test endpoint on port 5433. No development connection, changes to the original requirements, new packages or schema changes were needed.

## Findings and fixes

High means a workflow can become impossible to finish normally. Medium covers incorrect state, a missed control or an unhandled desktop error. Low covers misleading feedback or a recoverable display issue. Test names below identify the regression evidence in [tests](../tests).

| ID and severity | Failure and root cause | Change and evidence |
|---|---|---|
| D01 High · OPS-05–06, ENG-05 | A two-day rental at TRY 6 billion per day opened successfully. An on-time return exceeded NUMERIC(12,2) and left the rental open. Pickup validated only one day plus extras. | [Rentals](../app/services/rentals.py) checks every started 24-hour period through the due instant plus selected quantities before conversion. Return still bills actual elapsed UTC time. Naive charge timestamps are rejected. `test_pickup_checks_full_scheduled_charge_before_conversion` verifies atomic rejection and a valid near-limit settlement. `test_return_guards_and_zero_distance` covers missing time zones. |
| D02 Medium · OPS-03–04, OPS-08 | Windows raised OSError for calendar dates outside its epoch conversion range. The exception could escape the Qt callback before service validation. | [Allocation](../app/ui/schedule.py) constructs an aware Istanbul datetime from the displayed date and time. `test_calendar_outside_windows_epoch_range` checks 1900, 3002 and 9999, including a rejected past date. |
| D03 Medium · SEC-01, ENG-06 | A 64-unit Qt username field could split a supplementary character. The resulting lone surrogate raised UnicodeEncodeError during login. Password encoding could also fail. | [Database error translation](../app/db/connection.py) and [authentication](../app/services/accounts.py) now handle encoding errors without echoing the input. `test_unicode_truncation_does_not_break_login` checks rejection, password clearing and a successful subsequent login. |
| D04 Medium · AR-001, SEC-03–04 | An invalid password produced no failed create event. Revoked users could also fail before entering the audited block. | The audit boundary includes preflight and validation. Hashing stays outside locks. The mutation rechecks authorization under the advisory lock and commits with its success event. `test_create_preflight_failures_are_audited` checks failed, successful and denied events against the actors and targets. |
| D05 Medium · AR-001, SEC-02–03, DDL-02 | A revoked user could still see a notes dialog after a rejected save. A demoted Admin could retain account or audit screens after denial. Service checks already prevented those writes. | Close affected dialogs and reload authorized navigation or sign out. Preserve correctable last-Admin errors. [Desktop tests](../tests/test_desktop.py) cover `test_revoked_notes_editor_discards_protected_view` and `test_demoted_admin_loses_editor_and_audit_access`, including unchanged notes, user count and schema version. |
| D06 Medium · OPS-01, REP-01–05, ENG-04 | Under Read Committed, a booking committed between dashboard queries appeared in the list but was missing from the count. Fleet also fetched related lists in separate snapshots. | Only these multi-query reads request Repeatable Read. Scheduling and payment writers retain fresh Read Committed checks. `test_dashboard_keeps_one_snapshot_during_concurrent_reservation` observes a second connection commit between queries and proves the next refresh sees the change. A control run forcing the prior isolation reproduced the mismatch. |
| D07 Medium · OPS-05, OPS-07, DDL-02 | Payment and return forms trusted the selected row for display. Another receipt could leave a stale suggested amount. Notes and closed status could also be stale. The payment lock still prevented overpayment. | Read current rental state before opening, request review on changes, and refresh after details close. `test_staff_pickup_return_and_payment_with_intervening_receipt` and the revoked notes test exercise concurrent edits and settlement. |
| D08 Medium · DDL-01–02, ENG-03 | Setup accepted matching relation counts and migration history without checking active safeguards. Upgrade had the same blind spot. Found by inspection. | [Migration preflight](../app/repositories/migrations.py) checks named application triggers, FK triggers, validated FK and CHECK counts, the unique open-rental index and replication mode. `test_protection_check_rejects_drift_without_disabling_triggers` checks the live catalog and simulates damaged results. Installed triggers stayed enabled. |
| D09 Low · REP-01–05 | Reports Refresh reran the query with a cached branch list. A newly added second branch remained absent. | Reload options, keep selection by ID across renames and fall back to all branches after removal. `test_refresh_updates_branch_choices_and_preserves_selection_by_id` exercises all three cases. |
| D10 Low · OPS-01–02, OPS-06 | After a successful edit, a failed reload was overwritten with advice to clear filters. Deletion could also hide the reload failure. | [Catalog](../app/ui/catalog.py) preserves the write outcome and reload error together. `test_saved_edit_survives_reload_failure_and_shows_both_outcomes` verifies the actual saved mileage after recovery. |
| D11 Low · ENG-04 | A lock timeout was classified as a possible credential or connection failure. | Distinguish contention, deadlocks and serialization failures. Require a refresh without automatic replay. `test_lock_timeout_closes_connection_and_releases_prior_writes` forces a real timeout, checks rollback and connection closure, then retries after release. |

## Verification

| Check | Before at `93bd1d9` | After fixes |
|---|---|---|
| Complete unittest discovery, offscreen Qt | 65 passed in 32.424 s | 77 passed in 39.679 s, zero failures, errors or skips |
| Ruff lint and format | Passed, 63 files checked by formatter | Passed, 65 files checked by formatter |
| Dependencies | `pip check` passed | `pip check` passed and all six direct version pins matched |
| Startup | No separate pre-fix smoke run | Real entry point and event loop with test configuration substituted. Login visible, no connection attempt and exit code 0 |
| Database | Clean v1, 17 application and 60 internal triggers enabled | Same v1 and trigger counts, one setup event, 11 empty user and operational tables, no race schema, invalid index or unvalidated constraint |

Run the [README checks](../README.md#local-checks) alone against the clean test baseline. The full command used was `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` with `QT_QPA_PLATFORM=offscreen`. An intermediate calendar assertion was corrected after Qt clamped 1600 to 1752. The final test uses a selectable pre-1970 date.

- **Desktop and settlement.** Qt keyboard and mouse events opened real modal dialogs. Staff picked up a car, selected two extras and returned it at 42 km. A separate actor paid TRY 50.00 against TRY 150.20. The stale action refreshed, Staff paid TRY 100.20, and two receipts reconciled to zero balance and TRY 150.20 revenue. Existing tests also cover retry UUIDs, repricing, cancellations, maintenance, zero distance, expiry, delayed returns and Istanbul month boundaries.
- **Transactions.** The race fixture uses psql 17 and independent connections in disposable test schemas. Actual competing commits cover booking, cancellation, pickup, partial payment, global UUID collisions and last-Admin protection. A real lock timeout complements simulated failures. Savepoint tests inherit their outer isolation, so the dashboard concurrency test opens separate transactions.
- **Reports and upgrade.** A separate rollback-only v2 run applied and replayed the migration and demo. One upgrade success, 150 reservations, 80 rentals, 70 receipts and 16 maintenance records were observed. All five report totals matched independent expectations. SQL checks found zero confirmed overlaps, incorrect settlements, negative balances, mileage regressions or invalid receipt times. Receipt and extra sums were checked separately. Final catalog counts included 13 PKs, 15 FKs, 10 unique constraints and 69 CHECKs.
- **Coverage quality.** The former clean-setup test only checked an installed baseline and replay. It now says so. Race schemas execute table, integrity and reporting DDL. New UI tests exercise signal wiring and persisted results as well as widget state. Shared day arithmetic removes duplicated billing assumptions. No broad UI rewrite or speculative code deletion was needed.
- **Repository hygiene.** Reviewed the staged diff and scanned all 79 indexed files for sensitive filenames, credential patterns and the local database password without printing values. No matches were found. The example password is blank. The private environment, virtual environment, backups and private proposal path are ignored.

## Limitations and decisions

- The scheduled-charge guard assumes on-time settlement must be representable. An exceptional delay can still exceed the storage limit. The transaction rejects overflow without clipping charges. Such cases need an agreed recovery procedure.
- Authorization is checked at operation boundaries. An idle screen does not receive immediate remote revocation notifications. The trusted local database owner can bypass application policy through direct SQL. Protection checks are baseline-specific and do not prove every object definition is unchanged.
- Qt calls are synchronous. Database timeouts bound individual operations but a slow workstation can still pause the UI. Offscreen tests do not establish native scaling, focus or real outage behavior. The suite did not deliberately induce a deadlock or interrupt an actual commit.
- The installed test schema was preserved. Fresh setup from a completely empty database and operator recovery were not run. Identity sequences can advance during rollback-only tests. No changes to the relational model or ER diagrams were necessary.

## Manual verification checklist

These checks remain for the operator on an isolated, disposable installation using synthetic records.

- [ ] Confirm clean PostgreSQL 17 setup and replay on a fresh machine, then bootstrap once and verify a second bootstrap is denied.
- [ ] At normal and high Windows scaling, tab through login, both role menus, calendar popups, wide tables and payment dialogs. Check focus, keyboard actions and clipping.
- [ ] Use two windows to revoke an active account and demote an Admin. Verify the next protected operation closes the restricted view and review the audit event.
- [ ] Confirm responsiveness under slow I/O. Exercise a controlled connection interruption around a payment, reconcile history before any new request and verify a single receipt.
- [ ] Rehearse the [instructor walkthrough](DEMO_GUIDE.md) on the presentation machine. Keep the existing development database and its credentials out of the exercise.
