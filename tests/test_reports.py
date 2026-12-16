"""REP-01–05 and QA-01 against the dedicated rollback-only baseline."""

import os
import secrets
import unittest
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from PyQt6.QtWidgets import QApplication

from app.db.connection import Database, DatabaseError
from app.repositories import demo
from app.services.accounts import AccessDenied, Accounts, bootstrap
from app.services.catalog import Branch, Catalog, Vehicle
from app.services.demo import load_demo
from app.services.rentals import Rentals
from app.services.reports import REPORTS, ReportError, Reports
from app.services.schedule import ISTANBUL
from app.ui.window import Window
from tests.test_database import TestSession
from tests.test_schedule import HOUR, ScheduleFixture


class MonthTests(ScheduleFixture):
    def test_month_boundaries_and_historical_branch(self) -> None:
        midnight = datetime(2024, 2, 1, tzinfo=ISTANBUL)
        self.fixture(midnight - 4 * HOUR, midnight - HOUR)
        service = Rentals(self.accounts)
        with patch("app.repositories.schedule.now", return_value=midnight - 4 * HOUR):
            rid = service.pickup(self.service.reservations()[0], 0, {})
        with patch("app.repositories.schedule.now", return_value=midnight - HOUR):
            service.return_vehicle(service.rentals()[0], self.branch, 0)
        for when, amount in [(midnight - HOUR / 2, Decimal("75.50")), (midnight, Decimal(50))]:
            demo.receipt(self.conn, rid, self.accounts.current().id, when, amount, "Card", uuid4())
        other = self.catalog.save(Branch("ALT", "Other", "Demo Avenue"))
        self.catalog.save(replace(self.vehicle, branch_id=other.id), self.vehicle)
        reports = Reports(self.accounts)
        jan, feb = date(2024, 1, 1), date(2024, 2, 1)
        self.assertEqual(reports.run("Monthly revenue").rows, [(feb, 50), (jan, Decimal("75.50"))])
        self.assertEqual(reports.run("Monthly revenue", self.branch, feb, feb).total, 50)
        self.assertEqual(reports.run("Popular car models", self.branch, jan, jan).total, 1)
        self.assertEqual(reports.run("Branch activity", self.branch, jan, jan).total, 1)
        self.assertFalse(reports.run("Outstanding balances").rows)
        for report in REPORTS:
            self.assertFalse(reports.run(report, other.id).rows)
        with self.assertRaises(ReportError):
            reports.run("Branch activity", None, feb, jan)


class DemoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = self.enterContext(Database.load("test").transaction())
        self.assertEqual(self.conn.info.dbname, "car_rental_test")
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.session = TestSession(self.conn)
        self.secret = secrets.token_urlsafe(24)
        bootstrap(self.session, "operator", "Test Operator", self.secret)
        self.accounts = Accounts(self.session)
        self.accounts.login("operator", self.secret)
        self.reports = Reports(self.accounts)

    def test_demo_replay_integrity_and_charges(self) -> None:
        self.assertTrue(load_demo(self.accounts))
        self.assertFalse(load_demo(self.accounts))
        self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        self.assertEqual(
            self.conn.execute(
                """SELECT (SELECT count(*) FROM branches),(SELECT count(*) FROM car_models),
              (SELECT count(*) FROM cars),(SELECT count(*) FROM customers),
              (SELECT count(*) FROM reservations),(SELECT count(*) FROM rentals),
              (SELECT count(*) FROM extras),(SELECT count(*) FROM maintenance_records),
              (SELECT count(*) FROM reservations WHERE status='cancelled'),
              (SELECT count(*) FROM users)"""
            ).fetchone(),
            (4, 15, 60, 100, 150, 80, 8, 16, 16, 1),
        )
        self.assertEqual(
            self.conn.execute(
                """SELECT count(*) FROM rentals r WHERE returned_at IS NOT NULL AND
                total_charge <> ceil(extract(epoch FROM returned_at-picked_up_at)/86400)
                * daily_rate + coalesce((SELECT sum(quantity*unit_price) FROM rental_extras
                                        WHERE rental_id=r.id),0)"""
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.conn.execute(
                """WITH slots AS (
                SELECT car_id,starts_at,ends_at FROM reservations WHERE status<>'cancelled'
                UNION ALL SELECT car_id,starts_at,ends_at FROM maintenance_records
              ), windows AS (
                SELECT starts_at,lag(ends_at) OVER (PARTITION BY car_id ORDER BY starts_at) AS prev
                FROM slots)
              SELECT count(*) FROM windows WHERE prev>starts_at"""
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.conn.execute(
                """SELECT count(*) FROM rental_balances WHERE balance<0"""
            ).fetchone()[0],
            0,
        )

    def test_dashboard_and_report_aggregates(self) -> None:
        empty, upcoming = self.reports.dashboard()
        self.assertFalse(upcoming)
        self.assertEqual((empty.vehicles, empty.revenue, empty.outstanding), (0, 0, 0))
        load_demo(self.accounts)
        dash, upcoming = self.reports.dashboard()
        self.assertEqual(
            (
                dash.vehicles,
                dash.available,
                dash.active,
                dash.upcoming,
                dash.overdue,
                dash.maintenance,
                len(upcoming),
            ),
            (60, 40, 12, 50, 4, 4, 5),
        )
        total, month = self.conn.execute(
            """SELECT sum(amount),coalesce(sum(amount) FILTER
               (WHERE paid_at>=date_trunc('month',now())),0) FROM payments"""
        ).fetchone()
        outstanding = (
            self.conn.execute("SELECT sum(total_charge) FROM rentals").fetchone()[0] - total
        )
        self.assertGreater(outstanding, 0)
        self.assertEqual((dash.revenue, dash.outstanding), (month, outstanding))
        expected = [total, 80, 4, outstanding, 80]
        branches = Catalog(self.accounts).records(Branch)
        for name, value in zip(REPORTS, expected, strict=True):
            result = self.reports.run(name)
            self.assertEqual(result.total, value)
            self.assertEqual(sum(self.reports.run(name, b.id).total for b in branches), value)
            self.assertFalse(self.reports.run(name, None, date(2000, 1, 1), date(2000, 2, 1)).rows)
        models = self.reports.run("Popular car models").rows
        self.assertEqual(len(models), 15)
        self.assertEqual(models[0][-1], max(m[-1] for m in models))

    def test_collision_preserves_existing_records(self) -> None:
        catalog = Catalog(self.accounts)
        original = catalog.save(Branch("D-ANK", "Unrelated", "Test road"))
        with self.assertRaises(DatabaseError):
            load_demo(self.accounts)
        self.assertEqual(catalog.records(Branch), [original])
        self.assertEqual(catalog.records(Vehicle), [])

    def test_refresh_updates_branch_choices_and_preserves_selection_by_id(self) -> None:
        catalog = Catalog(self.accounts)
        branch = catalog.save(Branch("HQ", "Test", "Test street"))
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(Accounts(self.session))
            try:
                window.login.username.setText("operator")
                window.login.password.setText(self.secret)
                window.login.submit.click()
                window.nav["Reports"].click()
                page = window.page
                page.branch.setCurrentIndex(1)
                catalog.save(Branch("ALT", "New", "Test street"))
                renamed = catalog.save(replace(branch, name="Renamed"), branch)
                page.refresh.click()
                self.assertEqual(page.branch.count(), 3)
                self.assertEqual(page.branch.currentData(), renamed.id)
                self.assertIn("Renamed", page.branch.currentText())
                catalog.delete(renamed)
                page.refresh.click()
                self.assertIsNone(page.branch.currentData())
                self.assertEqual(page.branch.count(), 2)
            finally:
                window.close()
                app.processEvents()

    def test_compact_lists_and_pickup_window(self) -> None:
        load_demo(self.accounts)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.accounts)
            window.resize(900, 620)
            window.show()
            try:
                window.login.username.setText("operator")
                window.login.password.setText(self.secret)
                window.login.submit.click()
                window.nav["Customers"].click()
                app.processEvents()
                table = window.page.table
                self.assertGreater(table.columnWidth(0), 120)
                window.nav["Reservations"].click()
                page = window.page
                first = page.visible[:4]
                page.filter.setCurrentText("Pickup window")
                self.assertEqual(len(page.visible), 4)
                self.assertEqual(page.visible, first)
                page.table.selectRow(0)
                self.assertTrue(page.pickup.isEnabled())
                page.filter.setCurrentText("Confirmed")
                self.assertFalse(page.pickup.isEnabled())
                page.table.selectRow(4)
                self.assertTrue(page.cancel.isEnabled())
                self.assertFalse(page.pickup.isEnabled())
                self.assertIn("Refresh", page.detail.text())
                for name in ("User Management", "Administration"):
                    window.nav[name].click()
                    window.page.search.setText("no-matching-event-or-account")
                    app.processEvents()
                    self.assertTrue(window.page.empty.isVisible(), name)
                    window.page.search.clear()
                    app.processEvents()
                    self.assertTrue(window.page.table.isVisible())
            finally:
                window.close()
                app.processEvents()

    def test_all_pages_both_roles_and_filters(self) -> None:
        self.accounts.create("desk", "Test Desk", "Staff", self.secret)
        self.accounts.upgrade()
        load_demo(self.accounts)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.accounts)
            window.show()
            try:
                for username in ("operator", "desk"):
                    window.login.username.setText(username)
                    window.login.password.setText(self.secret)
                    window.login.submit.click()
                    self.assertEqual(window.page.values["Available now"].text(), "40")
                    self.assertEqual(window.page.table.rowCount(), 5)
                    for name in list(window.nav):
                        window.nav[name].click()
                        app.processEvents()
                        self.assertTrue(window.nav[name].isChecked())
                        self.assertTrue(window.page.isVisible())
                    window.nav["Reports"].click()
                    page = window.page
                    for name in REPORTS:
                        page.report.setCurrentText(name)
                        self.assertGreater(page.table.rowCount(), 0)
                        page.range.setChecked(True)
                        page.branch.setCurrentIndex(1)
                        page.refresh.click()
                        self.assertTrue(page.summary.text())
                        page.range.setChecked(False)
                        page.branch.setCurrentIndex(0)
                    if username == "desk":
                        self.assertNotIn("Administration", window.nav)
                        with self.assertRaises(AccessDenied):
                            load_demo(self.accounts)
                    window.sign_out.click()
                    with self.assertRaises(AccessDenied):
                        self.reports.run("Monthly revenue")
                    with self.assertRaises(AccessDenied):
                        self.reports.dashboard()
            finally:
                window.close()
                app.processEvents()
