# Instructor demonstration

Use a trusted workstation with a synthetic development dataset. Follow [setup and demo loading](../README.md) first. Use only fictional records for changes, keep credentials off the projector and remember that operational changes persist. The loader skips repeats and does not reset dates.

```powershell
.\.venv\Scripts\python.exe -m app
```

## Walk through the application

1. **Sign in as Admin.** On a fresh demo load expect 60 cars, 40 available now, 12 open rentals including four overdue, four cars in maintenance and 50 future reservations. These are time-sensitive. Show Dashboard refresh and links.
2. **Demonstrate permissions.** In User Management create a synthetic Staff account with a private password. Edit its display name, change role and restore Staff. Deactivate it and show the audit events in Administration. Sign out and show that inactive login fails. Reactivate it as Admin. Sign in as Staff and show that both administrative pages disappear. The service checks the current user again. Show `tests/test_database.py` for the last-Admin guard and `tests/test_upgrade.py` for direct Staff denial.
3. **Prepare a vehicle and customer.** In Fleet add a branch, model with a TRY rate and vehicle. Search by plate, edit mileage and show the branch/model links. In Customers create a fictional driver with a unique license and future expiry. Open **View history** before and after the rental. In Extras create a 25 TRY service.
4. **Reserve.** Choose an Istanbul start a few minutes ahead and an end tomorrow. Filter by branch and model, find available vehicles, select the car and driver, then reserve. Repeat the search for the same interval and show that the car is absent. Start a second booking exactly at the first end, then cancel it. Show that the slot is released. Try deleting the referenced vehicle and explain the protected history.
5. **Hand over.** Refresh Reservations and select **Pickup window**. For an immediate demo use a fresh DEMO 029–032 booking or wait until the new start. Pick up with two units of the extra. Show the converted booking and open **Rentals → Rental details**. Save a short internal note. Change the new service price in Extras and show the original line price in Rental details.
6. **Return and settle.** Select the rental and **Return vehicle**. Show rejection of a lower odometer, then submit the original branch and equal or higher mileage. Within 24 hours the total is one agreed daily rate plus 50 TRY. Record 10 TRY in Payments, show the remaining balance in Reports, pay the rest and open **Payment history**. The settled row disappears from outstanding balances. Check the updated vehicle mileage and customer history.
7. **Maintenance and delay.** Schedule work on the returned vehicle. Show its exclusion during the interval, filter by plate and complete work after it starts. Use **Overdue** to find delayed work or rentals. An open delay blocks new allocations. On release, actually overlapping bookings require manual review. Reconfirm a usable booking or cancel and rebook. For a deterministic example see `test_overdue_maintenance_flags_and_resolution` in `tests/test_schedule.py`.
8. **Reports.** Show all five reports, change the pickup branch and restrict the inclusive month range. Explain payment month for revenue, pickup count for models and branches, due month for overdue rentals and return month for unpaid balances. Compare unfiltered totals to the queries below. Refresh Dashboard after changes.

## Show SQL, transactions and the upgrade

Open the [ER diagram](ER_DIAGRAM.svg), [tables](../sql/tables.sql), [triggers](../sql/integrity.sql) and [views](../sql/reports.sql). Trace `Schedule.reserve` in [services](../app/services/schedule.py) to [handwritten SQL](../app/repositories/schedule.py). Show the bound values, vehicle row lock and fresh conflict check. In [Rentals.pay](../app/services/rentals.py) point out the rental lock and request UUID lookup before checking the remaining balance. Demonstrate real competing transactions and a reversible upgrade on the clean v1 **test** target, with no other test run active.

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_booking_race tests.test_rental_races tests.test_upgrade -v
```

The operator utility uses psql 17 and [baseline v1](../sql/baseline.sql). Show the separate [ALTER TABLE](../sql/migrations/002_rental_notes.sql). On a fresh v1 development install an Admin can use **Administration → Upgrade to v2**. Existing rentals get NULL notes. On v2 the same action confirms the installed version. Compare the ledger and success audit before and after replay. Never drop the column or run the migration file directly.

## Read-only SQL checks

Connect privately to the synthetic development database in PowerShell. Exit psql with `\q`.

```powershell
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -X -h 127.0.0.1 -p 5433 -U car_rental_user -d car_rental_dev -W
```

Expect 13 primary keys, 15 foreign keys and zero disabled triggers. Version 2 adds one nullable column and one successful upgrade event.

```sql
SELECT contype, count(*) FROM pg_constraint
WHERE connamespace = 'rental'::regnamespace AND contype IN ('p','f')
GROUP BY contype;
SELECT count(*) AS disabled FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
WHERE c.relnamespace='rental'::regnamespace AND t.tgenabled='D';
SELECT version, name, applied_at FROM rental.schema_migrations ORDER BY version;
SELECT schema_version, action, outcome, count(*) FROM rental.admin_audit_log
WHERE action IN ('setup','upgrade') GROUP BY 1,2,3 ORDER BY 1;
SELECT column_name, is_nullable FROM information_schema.columns
WHERE table_schema='rental' AND table_name='rentals' AND column_name='internal_notes';
```

Both anomaly queries should return zero rows. The strict inequalities allow adjacent intervals. Aggregate extra lines before joining balances so receipts cannot multiply the prices.

```sql
SELECT a.id, b.id FROM rental.reservations a JOIN rental.reservations b
  ON a.car_id=b.car_id AND a.id<b.id
 AND a.starts_at<b.ends_at AND b.starts_at<a.ends_at
WHERE a.status='confirmed' AND b.status='confirmed';

WITH lines AS (
  SELECT rental_id, sum(quantity * unit_price) AS extras
  FROM rental.rental_extras GROUP BY rental_id
)
SELECT r.id FROM rental.rentals r JOIN rental.rental_balances b ON b.rental_id=r.id
LEFT JOIN lines l ON l.rental_id=r.id
WHERE r.return_km<r.pickup_km OR b.balance<0
   OR r.total_charge <> r.daily_rate *
      greatest(1,ceil(extract(epoch FROM (r.returned_at-r.picked_up_at))/86400))
      + coalesce(l.extras,0);
```

With all filters cleared, compare the five views to the screen. For the initial dataset the two pickup sums both equal 80.

```sql
SELECT * FROM rental.monthly_revenue ORDER BY payment_month DESC;
SELECT * FROM rental.popular_models ORDER BY pickup_count DESC;
SELECT rental_id, due_at AT TIME ZONE 'Europe/Istanbul' AS due_local
FROM rental.overdue_rentals ORDER BY due_at;
SELECT * FROM rental.rental_balances WHERE balance>0 ORDER BY balance DESC;
SELECT * FROM rental.branch_activity ORDER BY pickup_month DESC, branch_id;
```
