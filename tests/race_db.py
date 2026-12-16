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
from app.services.accounts import Accounts, bootstrap
from app.services.catalog import Branch, Catalog, Customer, Model
from scripts.setup_db import run_psql
from tests.test_database import TestSession


class RaceFixture(unittest.TestCase):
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
    def connection(cls, *, snapshot: bool = False) -> Iterator[Connection]:
        with cls.db.transaction(snapshot=snapshot) as conn:
            conn.execute("SELECT set_config('search_path',%s,true)", ("pg_catalog," + cls.fixture,))
            if not conn.execute("SELECT to_regclass('reservations') IS NOT NULL").fetchone()[0]:
                raise RuntimeError("Missing isolated race fixture.")
            yield conn

    @classmethod
    def login(cls, conn: Connection) -> Accounts:
        account = Accounts(TestSession(conn))
        account.login("operator", cls.secret)
        return account

    def compete(
        self,
        first: Callable[[Accounts], object],
        second: Callable[[Accounts], object],
        *,
        rollback: bool = False,
    ) -> tuple[object, object]:
        with self.connection() as waiter, ThreadPoolExecutor(max_workers=1) as pool:
            employee = self.login(waiter)
            pid = waiter.info.backend_pid
            with self.connection() as holder, holder.transaction(force_rollback=rollback):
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
