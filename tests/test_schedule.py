"""Phase 06 integration tests on PostgreSQL 17, including the two desktop roles."""

import os
import secrets
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox

from app.db.connection import Database, DatabaseError
from app.repositories import schedule as repo
from app.services.accounts import AccessDenied, Accounts, bootstrap
from app.services.catalog import Branch, Catalog, Customer, Model, Vehicle
from app.services.schedule import ISTANBUL, Schedule, ScheduleError
from app.ui.schedule import Allocation
from app.ui.window import Window
from tests.test_database import TestSession

HOUR = timedelta(hours=1)


class ScheduleFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = self.enterContext(Database.load("test").transaction())
        self.assertEqual(self.conn.info.dbname, "car_rental_test")
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.session = TestSession(self.conn)
        self.secret = secrets.token_urlsafe(24)
        bootstrap(self.session, "operator", "Test Operator", self.secret)
        self.accounts = Accounts(self.session)
        self.accounts.login("operator", self.secret)
        self.catalog = Catalog(self.accounts)
        self.service = Schedule(self.accounts)
        self.branch = self.catalog.save(Branch("HQ", "Test Station", "Test Street")).id
        self.model = self.catalog.save(Model("Demo", "City", 2026, Decimal("125.50"))).id
        self.vehicle = self.catalog.save(Vehicle("TEST-01", self.branch, self.model, 0))
        self.car = self.vehicle.id
        self.customer = self.catalog.save(
            Customer("Test Customer", "555 0100", "TEST-LIC", date(2035, 1, 1))
        ).id
        self.now = repo.now(self.conn)
        self.start = self.now + 24 * HOUR
        self.end = self.start + 2 * HOUR

    def reserve(self, start: datetime, end: datetime) -> int:
        return self.service.reserve(self.branch, self.car, self.customer, start, end)

    def fixture(self, start: datetime, end: datetime) -> int:
        return self.conn.execute(
            """INSERT INTO reservations(car_id,branch_id,customer_id,created_at,starts_at,ends_at)
               VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
            (self.car, self.branch, self.customer, start - HOUR, start, end),
        ).fetchone()[0]

    def rental(self, due: datetime) -> None:
        bid = self.fixture(self.now - 4 * HOUR, due)
        self.conn.execute("UPDATE reservations SET status='converted' WHERE id=%s", (bid,))
        self.conn.execute(
            """INSERT INTO rentals(reservation_id,car_id,picked_up_at,due_at,pickup_km,daily_rate)
               SELECT id,car_id,starts_at,ends_at,0,125.50 FROM reservations WHERE id=%s""",
            (bid,),
        )
        self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")


class ScheduleTests(ScheduleFixture):
    def test_branch_model_activity_and_stale_selection(self) -> None:
        other = self.catalog.save(Branch("ALT", "Other", "Test Road")).id
        model = self.catalog.save(Model("Demo", "Tour", 2026, Decimal("200"))).id
        second = self.catalog.save(Vehicle("TEST-02", self.branch, model, 0))
        self.catalog.save(Vehicle("TEST-03", self.branch, model, 0, False))
        self.catalog.save(Vehicle("TEST-04", other, model, 0))
        found = self.service.available(self.branch, self.start, self.end)
        self.assertEqual({v.id for v in found}, {self.car, second.id})
        self.assertEqual(
            self.service.available(self.branch, self.start, self.end, model), [found[1]]
        )
        self.assertEqual(self.service.available(other, self.start, self.end, self.model), [])
        self.catalog.save(replace(self.vehicle, branch_id=other), self.vehicle)
        with self.assertRaises(ScheduleError):
            self.reserve(self.start, self.end)
        with self.assertRaises(ScheduleError):
            self.service.schedule(self.car, self.start, self.end, "Oil", branch_id=self.branch)
        with self.assertRaises(ScheduleError):
            self.service.reserve(
                other, self.car, self.customer, self.start, self.end, model_id=model
            )
        with self.assertRaises(DatabaseError):
            self.service.reserve(self.branch, second.id, -1, self.start, self.end)
        self.assertEqual(self.service.reservations(), [])

    def test_invalid_windows(self) -> None:
        for start, end in [
            (self.start, self.start),
            (self.end, self.start),
            (self.now - HOUR, self.end),
            (self.start.replace(tzinfo=None), self.end),
        ]:
            with self.subTest(start=start):
                with self.assertRaises(ScheduleError):
                    self.service.available(self.branch, start, end)
                with self.assertRaises(ScheduleError):
                    self.reserve(start, end)
                with self.assertRaises(ScheduleError):
                    self.service.schedule(self.car, start, end, "Inspection")
        with self.assertRaises(ScheduleError):
            self.service.schedule(self.car, self.start, self.end, "  ")

    def test_overlap_adjacency_cancel_and_rebook(self) -> None:
        self.reserve(self.start, self.end)
        (booking,) = self.service.reservations()
        self.assertEqual(self.service.available(self.branch, self.start, self.end), [])
        for start, end in [
            (self.start, self.end),
            (self.start + HOUR, self.end),
            (self.start - HOUR, self.end + HOUR),
            (self.end - HOUR, self.end + HOUR),
        ]:
            with self.assertRaises(ScheduleError):
                self.reserve(start, end)
        self.reserve(self.start - HOUR, self.start)
        self.reserve(self.end, self.end + HOUR)
        self.service.cancel(booking)
        with self.assertRaises(ScheduleError):
            self.service.cancel(booking)
        self.reserve(self.start, self.end)
        rows = self.catalog.history(self.customer)
        self.assertEqual([b.status for b in rows].count("confirmed"), 3)
        self.assertEqual([b.status for b in rows].count("cancelled"), 1)

    def test_maintenance_conflicts_and_vehicle_history(self) -> None:
        self.reserve(self.start, self.end)
        with self.assertRaises(ScheduleError):
            self.service.schedule(self.car, self.start, self.end, "Overlap")
        self.service.schedule(self.car, self.end, self.end + HOUR, "Inspection")
        with self.assertRaises(ScheduleError):
            self.reserve(self.end, self.end + HOUR)
        with self.assertRaises(ScheduleError):
            self.service.schedule(self.car, self.end, self.end + HOUR, "Duplicate")
        (work,) = self.service.maintenance(self.car)
        self.assertEqual(work.status, "Scheduled")
        with self.assertRaises(ScheduleError):
            self.service.complete(work)
        repo.schedule(self.conn, self.car, self.now - HOUR, self.now + HOUR, "Tires")
        current = self.service.maintenance(self.car)[1]
        self.assertEqual(self.service.complete(current, " Checked "), 0)
        with self.assertRaises(ScheduleError):
            self.service.complete(current)
        history = self.service.maintenance(self.car)
        self.assertEqual(history[1].completion_notes, "Checked")
        self.assertEqual(history[1].status, "Completed")
        self.assertEqual(self.service.maintenance(-1), [])
        self.reserve(self.now + HOUR / 2, self.now + HOUR)

    def test_open_rental_conflicts_and_due_boundary(self) -> None:
        self.rental(self.start)
        with self.assertRaises(ScheduleError):
            self.reserve(self.start - HOUR, self.start)
        with self.assertRaises(ScheduleError):
            self.service.schedule(self.car, self.start - HOUR, self.start, "Oil")
        (converted,) = self.service.reservations()
        with self.assertRaises(ScheduleError):
            self.service.cancel(converted)
        self.reserve(self.start, self.end)

    def test_overdue_rental_blocks_future_windows(self) -> None:
        self.reserve(self.start, self.end)
        self.rental(self.now - HOUR)
        self.assertTrue(self.service.reservations()[0].delayed)
        self.assertEqual(self.service.available(self.branch, self.end, self.end + HOUR), [])
        with self.assertRaises(ScheduleError):
            self.reserve(self.end, self.end + HOUR)
        with self.assertRaises(ScheduleError):
            self.service.schedule(self.car, self.end, self.end + HOUR, "Oil")

    def test_overdue_maintenance_flags_and_resolution(self) -> None:
        due = self.now - 2 * HOUR
        self.fixture(due, self.now - HOUR)
        self.fixture(self.now - HOUR, self.now + HOUR)
        self.reserve(self.start, self.end)
        repo.schedule(self.conn, self.car, due - HOUR, due, "Overdue")
        (work,) = self.service.maintenance()
        self.assertEqual(work.status, "Overdue")
        self.assertTrue(all(b.delayed for b in self.catalog.history(self.customer)))
        with self.assertRaises(ScheduleError):
            self.service.reconfirm(self.service.reservations()[1])
        self.assertEqual(self.service.available(self.branch, self.end, self.end + HOUR), [])
        with self.assertRaises(ScheduleError):
            self.reserve(self.end, self.end + HOUR)
        self.assertEqual(self.service.complete(work), 2)
        future, usable, expired = self.service.reservations()
        self.assertFalse(future.review_required or future.delayed)
        self.assertTrue(usable.review_required and expired.review_required)
        with self.assertRaisesRegex(ScheduleError, "expired"):
            self.service.reconfirm(expired)
        self.service.cancel(expired)
        self.service.reconfirm(usable)
        with self.assertRaises(ScheduleError):
            self.service.reconfirm(usable)
        self.assertFalse(any(b.review_required or b.delayed for b in self.service.reservations()))
        self.reserve(self.end, self.end + HOUR)

    def test_release_boundary_and_atomic_rollback(self) -> None:
        self.fixture(self.now - HOUR, self.now)
        self.fixture(self.now, self.now + HOUR)
        repo.schedule(self.conn, self.car, self.now - 2 * HOUR, self.now - HOUR, "Late work")
        (work,) = self.service.maintenance()
        with patch.object(repo, "flag_delay", side_effect=DatabaseError("write failed")):
            with self.assertRaises(DatabaseError):
                self.service.complete(work)
        self.assertIsNone(self.service.maintenance()[0].completed_at)
        self.assertFalse(any(b.review_required for b in self.service.reservations()))
        with patch.object(repo, "now", return_value=self.now):
            self.assertEqual(self.service.complete(work), 1)
        adjacent, expired = self.service.reservations()
        self.assertFalse(adjacent.review_required)
        self.assertTrue(expired.review_required)

    def test_revoked_staff_denied_on_all_operations(self) -> None:
        staff = self.accounts.create("desk", "Test Staff", "Staff", self.secret)
        account = Accounts(self.session)
        service = Schedule(account)
        with self.assertRaises(AccessDenied):
            service.reservations()
        account.login("desk", self.secret)
        service.reserve(self.branch, self.car, self.customer, self.start, self.end)
        service.schedule(self.car, self.end, self.end + HOUR, "Inspection")
        (booking,) = service.reservations()
        (work,) = service.maintenance()
        self.accounts.edit(staff, staff.username, staff.display_name, staff.role, active=False)
        for call in [
            service.reservations,
            service.maintenance,
            lambda: service.available(self.branch, self.start, self.end),
            lambda: service.reserve(self.branch, self.car, self.customer, self.start, self.end),
            lambda: service.schedule(self.car, self.start, self.end, "Inspection"),
            lambda: service.complete(work),
            lambda: service.cancel(booking),
            lambda: service.reconfirm(booking),
        ]:
            with self.assertRaises(AccessDenied):
                call()

    def test_calendar_outside_windows_epoch_range(self) -> None:
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(Accounts(self.session))
            try:
                window.login.username.setText("operator")
                window.login.password.setText(self.secret)
                window.login.submit.click()
                window.nav["Reservations"].click()
                dialog = Allocation(window.page)
                dialog.start.setDate(QDate(1900, 2, 1))
                dialog.end.setDate(QDate(9999, 2, 1))
                start, end = dialog.interval()
                self.assertEqual((start.year, end.year, end.tzinfo), (1900, 9999, ISTANBUL))
                dialog.find.click()
                self.assertIn("future", dialog.error.text())
                dialog.start.setDate(QDate(3002, 1, 1))
                dialog.find.click()
                self.assertEqual(dialog.vehicle.count(), 1)
            finally:
                window.close()
                app.processEvents()

    def test_admin_and_staff_desktop(self) -> None:
        self.accounts.create("desk", "Test Staff", "Staff", self.secret)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.accounts)
            window.show()
            try:
                for username in ("operator", "desk"):
                    window.login.username.setText(username)
                    window.login.password.setText(self.secret)
                    window.login.submit.click()
                    window.nav["Reservations"].click()
                    page = window.page
                    dialog = Allocation(page)
                    dialog.find.click()
                    self.assertEqual(dialog.vehicle.count(), 1)
                    dialog.vehicle.setCurrentIndex(0)
                    self.assertTrue(dialog.save.isDefault())
                    dialog.end.setDateTime(dialog.end.dateTime().addSecs(-60))
                    self.assertFalse(dialog.save.isEnabled())
                    self.assertTrue(dialog.find.isDefault())
                    dialog.find.click()
                    dialog.vehicle.setCurrentIndex(0)
                    dialog.customer.setCurrentIndex(0)
                    dialog.save.click()
                    self.assertTrue(dialog.result(), dialog.error.text())
                    page.load()
                    page.filter.setCurrentText("Confirmed")
                    page.search.setText("test customer")
                    self.assertEqual(len(page.visible), 1)
                    self.assertEqual(page.visible[0].starts_at, dialog.interval()[0])
                    page.table.selectRow(0)
                    with patch.object(
                        QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
                    ):
                        page.cancel.click()
                    self.assertFalse(page.visible)
                    window.nav["Maintenance"].click()
                    page = window.page
                    dialog = Allocation(page)
                    dialog.start.setDateTime(
                        dialog.start.dateTime().addDays(4 if username == "desk" else 3)
                    )
                    dialog.end.setDateTime(dialog.start.dateTime().addSecs(3600))
                    dialog.find.click()
                    dialog.vehicle.setCurrentIndex(0)
                    dialog.description.setText("Inspection")
                    dialog.save.click()
                    self.assertTrue(dialog.result(), dialog.error.text())
                    repo.schedule(self.conn, self.car, self.now - HOUR, self.now + HOUR, "Oil")
                    page.load()
                    page.filter.setCurrentText("In progress")
                    page.scope.setCurrentText("TEST-01")
                    page.table.selectRow(0)
                    with patch.object(QInputDialog, "getText", return_value=("Done", True)):
                        page.change.click()
                    self.assertFalse(page.visible)
                    page.filter.setCurrentText("Completed")
                    page.search.setText("done")
                    self.assertTrue(page.visible)
                    window.sign_out.click()
            finally:
                window.close()
                app.processEvents()
