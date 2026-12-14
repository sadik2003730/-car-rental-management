"""Independent Read Committed connections competing for one empty schedule."""

import secrets
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal

from psycopg import Connection

from app.db.connection import Database
from app.repositories import accounts, catalog, schedule
from app.services.accounts import Accounts, bootstrap, encode
from app.services.catalog import Branch, Customer, Model, Vehicle
from app.services.schedule import Schedule, ScheduleError
from tests.test_database import TestSession


class BookingRaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = Database.load("test")
        self.winner: int | None = None
        # Commit only shared master data and, in one scenario, a single maintenance slot.
        with self.db.transaction() as conn:
            self.assertEqual(conn.info.dbname, "car_rental_test")
            self.assertEqual(conn.execute("SELECT id FROM maintenance_records").fetchall(), [])
            self.assertEqual(conn.execute("SELECT id FROM cars").fetchall(), [])
            self.branch = catalog.save(conn, Branch("RACE", "Test branch", "Test road"))
            self.model = catalog.save(conn, Model("Demo", "Race", 2026, Decimal("100")))
            self.car = catalog.save(conn, Vehicle("RACE-1", self.branch, self.model, 0))
            self.other = catalog.save(conn, Vehicle("RACE-2", self.branch, self.model, 0))
            self.customer = catalog.save(
                conn, Customer("Test driver", "555 0100", "RACE", date(2035, 1, 1))
            )
            self.start = schedule.now(conn) + timedelta(days=2)
            self.end = self.start + timedelta(hours=2)
        self.addCleanup(self.cleanup_rows)
        self.waiter = self.enterContext(self.db.transaction())
        self.enterContext(self.waiter.transaction(force_rollback=True))
        session = TestSession(self.waiter)
        secret = secrets.token_urlsafe(24)
        bootstrap(session, "operator", "Test operator", secret)
        operator = Accounts(session)
        operator.login("operator", secret)
        self.service = Schedule(operator)

    def cleanup_rows(self) -> None:
        with self.db.transaction() as conn:
            self.assertEqual(conn.info.dbname, "car_rental_test")
            if self.winner is not None:
                # History forbids DELETE. Refuse cleanup if any other row exists.
                conn.execute("LOCK TABLE maintenance_records IN ACCESS EXCLUSIVE MODE")
                self.assertEqual(
                    conn.execute(
                        "SELECT id,car_id,starts_at,ends_at,description FROM maintenance_records"
                    ).fetchall(),
                    [(self.winner, self.car, self.start, self.end, "Test inspection")],
                )
                conn.execute("TRUNCATE maintenance_records RESTRICT")
            conn.execute("DELETE FROM cars WHERE id IN (%s,%s)", (self.car, self.other))
            conn.execute("DELETE FROM customers WHERE id=%s", (self.customer,))
            conn.execute("DELETE FROM car_models WHERE id=%s", (self.model,))
            conn.execute("DELETE FROM branches WHERE id=%s", (self.branch,))

    def reserve(self, car: int) -> int:
        return self.service.reserve(self.branch, car, self.customer, self.start, self.end)

    def wait_for_lock(self, holder: Connection) -> None:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if holder.execute(
                "SELECT pg_backend_pid()=ANY(pg_blocking_pids(%s))", (self.waiter.info.backend_pid,)
            ).fetchone()[0]:
                return
            time.sleep(0.01)
        self.fail("The second connection did not wait on the vehicle lock.")

    def test_reservation_rechecks_after_maintenance_commit(self) -> None:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.db.transaction() as first:
                self.assertNotEqual(first.info.backend_pid, self.waiter.info.backend_pid)
                schedule.lock_car(first, self.car)
                winner = schedule.schedule(first, self.car, self.start, self.end, "Test inspection")
                # Uncommitted work is invisible. Another vehicle remains writable.
                self.assertEqual(len(self.service.available(self.branch, self.start, self.end)), 2)
                self.reserve(self.other)
                pending = pool.submit(self.reserve, self.car)
                self.wait_for_lock(first)
            self.winner = winner
            with self.assertRaisesRegex(ScheduleError, "unavailable"):
                pending.result(timeout=5)
        with self.db.transaction() as check:
            self.assertEqual([r.id for r in schedule.maintenance(check, self.car)], [winner])
            self.assertFalse(schedule.reservations(check))

    def test_competing_reservation_waits_for_first_to_roll_back(self) -> None:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.db.transaction() as first, first.transaction(force_rollback=True):
                secret = secrets.token_urlsafe(24)
                accounts.insert(first, "desk", "Test desk", "Staff", encode(secret))
                staff = Accounts(TestSession(first))
                staff.login("desk", secret)
                Schedule(staff).reserve(self.branch, self.car, self.customer, self.start, self.end)
                pending = pool.submit(self.reserve, self.car)
                self.wait_for_lock(first)
            winner = pending.result(timeout=5)
        self.assertEqual([r.id for r in self.service.reservations()], [winner])
        self.assertFalse(self.service.maintenance())
