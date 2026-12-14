"""OPS-01 and OPS-02 on the isolated test database, with rollback-only fixtures."""

import os
import secrets
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QTabWidget

from app.db.connection import Database, DatabaseError
from app.services.accounts import AccessDenied, Accounts, bootstrap
from app.services.catalog import Branch, Catalog, CatalogError, Customer, Model, Vehicle
from app.ui.catalog import CustomerHistory, Editor
from app.ui.window import Window
from tests.test_database import TestSession


class CatalogTests(unittest.TestCase):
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
        self.branch = self.catalog.save(Branch(" stk ", "Test Station", "North Road"))
        self.model = self.catalog.save(Model("Demo", "City", 2025, Decimal("123.455")))
        self.car = self.catalog.save(Vehicle(" demo-01 ", self.branch.id, self.model.id, 100))
        self.customer = self.catalog.save(
            Customer("Test Customer", "555 0100", " ab-001 ", date(2035, 1, 1))
        )

    def booking(self) -> int:
        return self.conn.execute(
            """INSERT INTO reservations (car_id,customer_id,branch_id,created_at,starts_at,ends_at)
               VALUES (%s,%s,%s,now()-interval '3 days',now()-interval '2 days',
                        now()-interval '1 day') RETURNING id""",
            (self.car.id, self.customer.id, self.branch.id),
        ).fetchone()[0]

    def test_fleet_crud_and_search(self) -> None:
        self.assertEqual(self.model.daily_rate, Decimal("123.46"))
        self.assertEqual(self.car.plate, "DEMO-01")
        self.assertEqual(self.branch.code, "STK")
        self.assertEqual(self.catalog.records(Vehicle, "city"), [self.car])
        self.assertEqual(self.catalog.records(Branch, "north"), [self.branch])
        self.assertEqual(self.catalog.records(Model, "2025"), [self.model])
        self.assertEqual(self.catalog.records(Vehicle, "%"), [])
        branch = self.catalog.save(
            replace(self.branch, name="Airport", phone="+90 555 0100"), self.branch
        )
        model = self.catalog.save(replace(self.model, daily_rate=Decimal("90.50")), self.model)
        car = self.catalog.save(
            replace(self.car, plate="TEST-02", mileage_km=200, is_active=False), self.car
        )
        self.assertEqual(self.catalog.fleet(), ([branch], [model], [car]))
        for row in (car, model, branch):
            self.catalog.delete(row)
            self.assertEqual(self.catalog.records(type(row)), [])

    def test_customer_crud_and_empty_history(self) -> None:
        self.assertEqual(self.customer.license_number, "AB-001")
        self.assertEqual(self.catalog.history(self.customer.id), [])
        changed = self.catalog.save(
            replace(
                self.customer,
                full_name="Demo O'Neil",
                phone="555 0101",
                email="contact@example.test",
                license_number="lic002",
                license_expires_on=date(2020, 1, 1),
            ),
            self.customer,
        )
        self.assertEqual(changed.license_number, "LIC002")
        self.assertEqual(self.catalog.records(Customer, "O'Neil"), [changed])
        self.assertEqual(self.catalog.records(Customer, "' OR true --"), [])
        self.catalog.delete(changed)
        self.assertEqual(self.catalog.records(Customer), [])

    def test_duplicates_and_rollback(self) -> None:
        for row, detail in [
            (self.branch, "code"),
            (self.model, "make"),
            (self.car, "plate"),
            (self.customer, "license"),
        ]:
            with self.subTest(detail), self.assertRaisesRegex(DatabaseError, detail):
                self.catalog.save(replace(row, id=None))
        self.assertEqual(self.catalog.records(Vehicle), [self.car])

    def test_invalid_inputs(self) -> None:
        for row in [
            replace(self.branch, name="  "),
            replace(self.branch, phone="invalid"),
            replace(self.model, model_year=999),
            replace(self.model, daily_rate=Decimal("NaN")),
            replace(self.model, daily_rate=Decimal("Infinity")),
            replace(self.model, daily_rate=Decimal("-1")),
            replace(self.car, branch_id=0),
            replace(self.car, plate="  "),
            replace(self.car, mileage_km=-1),
            replace(self.customer, email="invalid"),
            replace(self.customer, license_number=""),
            replace(self.customer, phone=""),
        ]:
            with self.subTest(kind=type(row).__name__), self.assertRaises(CatalogError):
                self.catalog.save(replace(row, id=None))
        with self.assertRaisesRegex(CatalogError, "decrease"):
            self.catalog.save(replace(self.car, mileage_km=99), self.car)
        with self.assertRaises(DatabaseError):
            self.catalog.save(replace(self.car, branch_id=999999999), self.car)

    def test_stale_edits_and_references(self) -> None:
        for record in (self.branch, self.model):
            with self.assertRaisesRegex(DatabaseError, "referenced"):
                self.catalog.delete(record)
        changed = self.catalog.save(replace(self.car, mileage_km=123), self.car)
        with self.assertRaises(CatalogError):
            self.catalog.delete(self.car)
        with self.assertRaises(CatalogError):
            self.catalog.save(replace(self.car, plate="OLD"), self.car)
        self.assertEqual(self.catalog.records(Vehicle), [changed])

    def test_live_booking_and_preserved_history(self) -> None:
        bid = self.booking()
        other = self.catalog.save(Branch("ALT", "Alternative", "Test Road"))
        for candidate in (
            replace(self.car, is_active=False),
            replace(self.car, branch_id=other.id),
        ):
            with self.assertRaises(CatalogError):
                self.catalog.save(candidate, self.car)
        self.conn.execute(
            """UPDATE reservations SET status='cancelled',cancelled_at=now()
                             WHERE id=%s""",
            (bid,),
        )
        with self.assertRaises(DatabaseError):
            self.catalog.delete(self.customer)
        with self.assertRaisesRegex(CatalogError, "deactivate"):
            self.catalog.delete(self.car)
        with self.assertRaises(CatalogError):
            self.catalog.save(replace(self.model, model_name="Changed"), self.model)
        archived = self.catalog.save(
            replace(self.car, is_active=False, branch_id=other.id), self.car
        )
        self.assertFalse(archived.is_active)
        (entry,) = self.catalog.history(self.customer.id)
        self.assertEqual(
            (entry.status, entry.branch, entry.rental_id), ("cancelled", self.branch.name, None)
        )

    def test_open_and_returned_rental_history(self) -> None:
        bid = self.booking()
        self.conn.execute("UPDATE reservations SET status='converted' WHERE id=%s", (bid,))
        self.conn.execute(
            """INSERT INTO rentals (reservation_id,car_id,picked_up_at,due_at,
                            pickup_km,daily_rate)
                            SELECT id,car_id,starts_at,ends_at,100,123.46 FROM reservations
                            WHERE id=%s""",
            (bid,),
        )
        self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        (entry,) = self.catalog.history(self.customer.id)
        self.assertIsNotNone(entry.rental_id)
        self.assertIsNone(entry.returned_at)
        with self.assertRaises(CatalogError):
            self.catalog.save(replace(self.car, mileage_km=101), self.car)
        with self.assertRaises(CatalogError):
            self.catalog.save(replace(self.car, is_active=False), self.car)
        self.conn.execute(
            """UPDATE rentals SET returned_at=due_at,return_km=100,
                             total_charge=daily_rate WHERE id=%s""",
            (entry.rental_id,),
        )
        self.catalog.save(replace(self.model, daily_rate=Decimal("999")), self.model)
        self.catalog.save(replace(self.customer, phone="555 0102"), self.customer)
        other = self.catalog.save(replace(self.customer, id=None, license_number="OTHER"))
        self.assertEqual(self.catalog.history(other.id), [])
        (closed,) = self.catalog.history(self.customer.id)
        self.assertEqual(closed.total_charge, Decimal("123.46"))
        self.assertEqual(closed.returned_at, entry.due_at)

    def test_unfinished_maintenance(self) -> None:
        self.conn.execute(
            """INSERT INTO maintenance_records(car_id,starts_at,ends_at,description)
                             VALUES (%s,now(),now()+interval '1 day','Fixture')""",
            (self.car.id,),
        )
        with self.assertRaises(CatalogError):
            self.catalog.save(replace(self.car, is_active=False), self.car)
        with self.assertRaises(CatalogError):
            self.catalog.delete(self.car)

    def test_staff_and_revoked_session(self) -> None:
        staff = self.accounts.create("desk", "Test Staff", "Staff", self.secret)
        session = Accounts(self.session)
        catalog = Catalog(session)
        with self.assertRaises(AccessDenied):
            catalog.records(Customer)
        session.login("desk", self.secret)
        extra = catalog.save(Branch("TWO", "Second", "Test Road"))
        updated = catalog.save(replace(self.car, branch_id=extra.id), self.car)
        self.assertEqual(catalog.records(Vehicle), [updated])
        customer = catalog.save(replace(self.customer, id=None, license_number="STAFF"))
        self.assertEqual(catalog.history(customer.id), [])
        catalog.delete(customer)
        self.accounts.edit(staff, staff.username, staff.display_name, staff.role, active=False)
        for call in [
            catalog.fleet,
            lambda: catalog.records(Customer),
            lambda: catalog.history(self.customer.id),
            lambda: catalog.delete(updated),
            lambda: catalog.save(Branch("NO", "Denied", "Road")),
        ]:
            with self.assertRaises(AccessDenied):
                call()

    def test_fleet_editors_and_history_dialog(self) -> None:
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.accounts)
            window.show()
            app.processEvents()
            try:
                window.login.username.setText("operator")
                window.login.password.setText(self.secret)
                window.login.submit.click()
                window.nav["Fleet"].click()
                page = window.page
                page.tabs.setCurrentIndex(2)
                editor = Editor(page, None)
                editor.code.setText("ALT")
                editor.name.setText("Second")
                editor.address.setText("Test Street")
                editor.save.click()
                self.assertTrue(editor.result())
                page.tabs.setCurrentIndex(1)
                editor = Editor(page, self.model)
                editor.rate.setText("500,125")
                editor.save.click()
                self.assertEqual(editor.saved.daily_rate, Decimal("500.13"))
                page.tabs.setCurrentIndex(0)
                editor = Editor(page, self.car)
                editor.branch.setCurrentIndex(0)
                editor.mileage.setText("120")
                editor.save.click()
                self.assertTrue(editor.result())
                page.load()
                page.location.setCurrentText("STK")
                self.assertFalse(page.visible)
                page.location.setCurrentText("ALT")
                self.assertEqual(page.visible, [editor.saved])
                self.car = editor.saved
                self.branch = page.branches[self.car.branch_id]
                self.booking()
                window.nav["Customers"].click()
                history = CustomerHistory(
                    window.page, self.customer, self.catalog.history(self.customer.id)
                )
                tabs = history.findChild(QTabWidget)
                self.assertEqual(tabs.tabText(0), "Reservations (1)")
                self.assertEqual(tabs.tabText(1), "Rentals (0)")
            finally:
                window.close()
                app.processEvents()

    def test_desktop_tabs_filters_and_customer_editor(self) -> None:
        self.accounts.create("desk", "Test Staff", "Staff", self.secret)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.accounts)
            window.show()
            app.processEvents()
            try:
                for username in ("operator", "desk"):
                    window.login.username.setText(username)
                    window.login.password.setText(self.secret)
                    window.login.submit.click()
                    window.nav["Fleet"].click()
                    page = window.page
                    page.filter.setCurrentText("Inactive")
                    self.assertFalse(page.visible)
                    page.filter.setCurrentText("Active")
                    self.assertEqual(page.visible, [self.car])
                    page.tabs.setCurrentIndex(1)
                    self.assertEqual(page.visible, [self.model])
                    page.tabs.setCurrentIndex(2)
                    self.assertEqual(page.visible, [self.branch])
                    window.nav["Customers"].click()
                    page = window.page
                    page.search.setText("AB-001")
                    self.assertEqual(page.visible, [self.customer])
                    editor = Editor(page, None)
                    editor.name.setText("Example")
                    editor.phone.setText("555 0000")
                    editor.license.setText(username)
                    editor.expiry.setText("bad")
                    editor.save.click()
                    self.assertTrue(editor.error.text())
                    editor.expiry.setText("2001-02-03")
                    editor.save.click()
                    self.assertTrue(editor.result())
                    page.load()
                    page.search.setText(username)
                    page.filter.setCurrentText("Expired")
                    self.assertEqual(page.visible, [editor.saved])
                    history = CustomerHistory(page, editor.saved, [])
                    self.assertEqual(history.findChild(QTabWidget).count(), 2)
                    window.sign_out.click()
            finally:
                window.close()
                app.processEvents()
