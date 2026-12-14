"""Commit real competing writes inside an isolated copy of the protected tables."""

import secrets
import time
import unittest
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from psycopg import Connection

from app.db.connection import Database
from app.repositories import schedule
from app.services.accounts import Accounts, bootstrap
from app.services.catalog import Branch, Catalog, Customer, Model, Vehicle
from app.services.rentals import RentalError, Rentals
from app.services.schedule import Reservation, Schedule, ScheduleError
from scripts.setup_db import run_psql
from tests.test_database import TestSession


class RentalRaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = Database.load("test")
        cls.fixture = "race_" + uuid4().hex
        with cls.db.transaction() as conn:
            if conn.info.dbname != "car_rental_test":
                raise RuntimeError("A dedicated test database is required.")
        cls.fixture_script("false")
        cls.addClassCleanup(cls.fixture_script, "true")
        cls.secret = secrets.token_urlsafe(24)
        with cls.connection() as conn:
            session = TestSession(conn)
            bootstrap(session, "operator", "Test operator", cls.secret)
            catalog = Catalog(cls.login(conn))
            cls.branch = catalog.save(Branch("RACE", "Test branch", "Test road")).id
            cls.model = catalog.save(Model("Demo", "City", 2026, Decimal("100"))).id
            cls.customer = catalog.save(
                Customer("Test Driver", "555 0100", "TEST", date(2035, 1, 1))
            ).id

    @classmethod
    def fixture_script(cls, cleanup: str) -> None:
        run_psql(
            cls.db,
            Path(__file__).with_name("race_fixture.sql"),
            "-v",
            f"fixture={cls.fixture}",
            "-v",
            f"cleanup={cleanup}",
        )
        if cleanup == "true":
            with cls.db.transaction() as conn:
                if conn.execute("SELECT to_regnamespace(%s)", (cls.fixture,)).fetchone()[0]:
                    raise RuntimeError("Race fixture cleanup failed.")

    @classmethod
    @contextmanager
    def connection(cls) -> Iterator[Connection]:
        with cls.db.transaction() as conn:
            conn.execute("SELECT set_config('search_path',%s,true)", ("pg_catalog," + cls.fixture,))
            if not conn.execute("SELECT to_regclass('reservations') IS NOT NULL").fetchone()[0]:
                raise RuntimeError("Missing isolated race fixture.")
            yield conn

    @classmethod
    def login(cls, conn: Connection) -> Accounts:
        account = Accounts(TestSession(conn))
        account.login("operator", cls.secret)
        return account

    def booking(self) -> Reservation:
        with self.connection() as conn:
            car = Catalog(self.login(conn)).save(
                Vehicle(uuid4().hex.upper(), self.branch, self.model, 0)
            )
            conn.execute(
                """INSERT INTO reservations
                      (car_id,branch_id,customer_id,created_at,starts_at,ends_at)
                   VALUES (%s,%s,%s,now()-interval '2 hours',now()-interval '1 hour',
                           now()+interval '1 hour')""",
                (car.id, self.branch, self.customer),
            )
            return next(b for b in schedule.reservations(conn) if b.car_id == car.id)

    def returned(self) -> int:
        booking = self.booking()
        with self.connection() as conn:
            service = Rentals(self.login(conn))
            rid = service.pickup(booking, 0, {})
            service.return_vehicle(
                next(r for r in service.rentals() if r.id == rid), self.branch, 0
            )
            return rid

    def compete(
        self, first: Callable[[Accounts], object], second: Callable[[Accounts], object]
    ) -> tuple[object, object]:
        with self.connection() as waiter, ThreadPoolExecutor(max_workers=1) as pool:
            employee = self.login(waiter)
            pid = waiter.info.backend_pid
            with self.connection() as holder:
                self.assertNotEqual(pid, holder.info.backend_pid)
                result = first(self.login(holder))
                pending = pool.submit(second, employee)
                deadline = time.monotonic() + 3
                while not holder.execute(
                    "SELECT pg_backend_pid()=ANY(pg_blocking_pids(%s))", (pid,)
                ).fetchone()[0]:
                    if time.monotonic() >= deadline:
                        self.fail("Second transaction did not wait for the first.")
                    time.sleep(0.01)
            return result, pending.result(timeout=5)

    def test_cancel_and_pickup_in_both_orders(self) -> None:
        cancelled = self.booking()
        with self.assertRaisesRegex(RentalError, "confirmed"):
            self.compete(
                lambda a: Schedule(a).cancel(cancelled),
                lambda a: Rentals(a).pickup(cancelled, 0, {}),
            )
        converted = self.booking()
        with self.assertRaises(ScheduleError):
            self.compete(
                lambda a: Rentals(a).pickup(converted, 0, {}),
                lambda a: Schedule(a).cancel(converted),
            )
        with self.connection() as conn:
            rows = {b.id: b for b in schedule.reservations(conn)}
            self.assertEqual(rows[cancelled.id].status, "cancelled")
            self.assertIsNone(rows[cancelled.id].rental_id)
            self.assertEqual(rows[converted.id].status, "converted")
            self.assertIsNotNone(rows[converted.id].rental_id)

    def test_duplicate_pickup(self) -> None:
        booking = self.booking()

        def pickup(account: Accounts) -> int:
            return Rentals(account).pickup(booking, 10, {})

        with self.assertRaisesRegex(RentalError, "confirmed"):
            self.compete(pickup, pickup)
        with self.connection() as conn:
            rows = Rentals(self.login(conn)).rentals()
            self.assertEqual(sum(r.reservation_id == booking.id for r in rows), 1)

    def test_distinct_requests_cannot_overpay(self) -> None:
        rid = self.returned()

        def pay(account: Accounts) -> object:
            return Rentals(account).pay(rid, "70", "cash", uuid4())

        with self.assertRaisesRegex(RentalError, "balance"):
            self.compete(pay, pay)
        with self.connection() as conn:
            row, entries = Rentals(self.login(conn)).statement(rid)
            self.assertEqual((row.paid, row.balance, len(entries)), (70, 30, 1))

    def test_same_request_reconciles_even_when_paid_in_full(self) -> None:
        rid = self.returned()
        key = uuid4()

        def pay(account: Accounts) -> object:
            return Rentals(account).pay(rid, "100", "card", key)

        first, retry = self.compete(pay, pay)
        self.assertEqual(first, retry)
        with self.connection() as conn:
            self.assertEqual(Rentals(self.login(conn)).history(rid), [first])

    def test_cross_rental_uuid_collision_rolls_back(self) -> None:
        one, two = self.returned(), self.returned()
        key = uuid4()
        with self.assertRaisesRegex(RentalError, "different"):
            self.compete(
                lambda a: Rentals(a).pay(one, "10", "cash", key),
                lambda a: Rentals(a).pay(two, "10", "cash", key),
            )
        with self.connection() as conn:
            service = Rentals(self.login(conn))
            self.assertEqual(len(service.history(one)), 1)
            self.assertFalse(service.history(two))
