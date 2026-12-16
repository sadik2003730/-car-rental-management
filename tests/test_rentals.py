"""Phase 07 exercises the installed baseline with rollback-only fixtures."""

import os
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from PyQt6.QtWidgets import QApplication

from app.db.connection import DatabaseError
from app.repositories import rentals as repo
from app.repositories import schedule
from app.services.accounts import AccessDenied, Accounts
from app.services.catalog import CatalogError, Customer, Extra, Model, Vehicle
from app.services.rentals import Rental, RentalError, Rentals, charge
from app.services.schedule import Reservation, ScheduleError
from app.ui.catalog import Editor
from app.ui.rentals import Details, Payment, Pickup, ReturnVehicle
from app.ui.window import Window
from tests.test_schedule import HOUR, ScheduleFixture


class RentalTests(ScheduleFixture):
    def setUp(self) -> None:
        super().setUp()
        self.rentals = Rentals(self.accounts)
        self.extra = self.catalog.save(Extra("Navigation", Decimal("12.345")))

    def booking(self) -> Reservation:
        self.fixture(self.now - HOUR, self.now + HOUR)
        return self.service.reservations()[0]

    def start_rental(self) -> Rental:
        self.rentals.pickup(self.booking(), 100, {})
        return self.rentals.rentals()[0]

    def test_pickup_duplicate_and_history(self) -> None:
        booking = self.booking()
        rid = self.rentals.pickup(booking, 100, {self.extra.id: 2})
        self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        (history,) = self.catalog.history(self.customer)
        self.assertEqual((history.rental_id, history.status), (rid, "converted"))
        self.assertEqual(history.due_at, booking.ends_at)
        self.assertEqual(self.catalog.records(Vehicle)[0].mileage_km, 100)
        with self.assertRaises(RentalError):
            self.rentals.pickup(booking, 100, {})
        with self.assertRaises(ScheduleError):
            self.service.cancel(booking)
        self.assertEqual(len(self.rentals.rentals()), 1)

    def test_pickup_validates_time_eligibility_review_and_mileage(self) -> None:
        self.fixture(self.now - 2 * HOUR, self.now - HOUR)
        self.fixture(self.now + HOUR, self.now + 2 * HOUR)
        future, past = self.service.reservations()
        for booking in (past, future):
            with self.assertRaisesRegex(RentalError, "interval"):
                self.rentals.pickup(booking, 0, {})
        self.fixture(self.now - HOUR, self.now + HOUR)
        booking = self.service.reservations()[1]
        with patch.object(schedule, "now", return_value=booking.ends_at):
            with self.assertRaisesRegex(RentalError, "interval"):
                self.rentals.pickup(booking, 0, {})
        self.catalog.save(replace(self.vehicle, mileage_km=5), self.vehicle)
        with self.assertRaises(RentalError):
            self.rentals.pickup(booking, 4, {})
        self.conn.execute("UPDATE reservations SET review_required=true WHERE id=%s", (booking.id,))
        with self.assertRaisesRegex(RentalError, "review"):
            self.rentals.pickup(booking, 5, {})
        self.service.reconfirm(booking)
        (person,) = self.catalog.records(Customer)
        self.catalog.save(
            replace(person, license_expires_on=self.now.date() - timedelta(days=1)), person
        )
        with self.assertRaisesRegex(RentalError, "license"):
            self.rentals.pickup(booking, 5, {})

    def test_pickup_blocked_by_delay_then_cancellation(self) -> None:
        booking = self.booking()
        schedule.schedule(
            self.conn, self.car, self.now - 2 * HOUR, booking.starts_at, "Late service"
        )
        with self.assertRaisesRegex(RentalError, "unavailable"):
            self.rentals.pickup(booking, 5, {})
        self.service.cancel(booking)
        with self.assertRaisesRegex(RentalError, "confirmed"):
            self.rentals.pickup(booking, 5, {})

    def test_overdue_rental_blocks_adjacent_pickup(self) -> None:
        booking = self.booking()
        self.rental(booking.starts_at)
        with self.assertRaisesRegex(RentalError, "unavailable"):
            self.rentals.pickup(booking, 100, {})
        self.assertTrue(self.service.reservations()[0].delayed)

    def test_license_valid_through_pickup_day_and_rate_recheck(self) -> None:
        booking = self.booking()
        (person,) = self.catalog.records(Customer)
        self.catalog.save(replace(person, license_expires_on=self.now.date()), person)
        offer = self.rentals.offer(booking)
        (model,) = self.catalog.records(Model)
        self.catalog.save(replace(model, daily_rate=Decimal("140")), model)
        with self.assertRaisesRegex(RentalError, "prices"):
            self.rentals.pickup(booking, 0, {}, offer=offer)
        with patch.object(schedule, "now", return_value=self.now):
            self.rentals.pickup(booking, 0, {}, offer=self.rentals.offer(booking))
        self.assertEqual(self.rentals.rentals()[0].daily_rate, Decimal("140.00"))

    def test_extras_prices_quantities_and_stale_offer(self) -> None:
        booking = self.booking()
        self.assertEqual(self.catalog.records(Extra, "nav"), [self.extra])
        self.assertEqual(self.extra.unit_price, Decimal("12.35"))
        with self.assertRaises(CatalogError):
            self.catalog.save(Extra("Test", Decimal("-0.001")))
        with self.assertRaises(DatabaseError):
            self.catalog.save(Extra("Navigation", Decimal(0)))
        for quantity in (0, -1, 1.5, True, 2147483648):
            with self.assertRaises(RentalError):
                self.rentals.pickup(booking, 0, {self.extra.id: quantity})
        offer = self.rentals.offer(booking)
        new = self.catalog.save(replace(self.extra, unit_price=Decimal(0)), self.extra)
        with self.assertRaisesRegex(RentalError, "prices"):
            self.rentals.pickup(booking, 0, {self.extra.id: 1}, offer=offer)
        self.catalog.save(replace(new, is_active=False), new)
        self.assertFalse(self.rentals.offer(booking).extras)
        with self.assertRaisesRegex(RentalError, "inactive"):
            self.rentals.pickup(booking, 0, {new.id: 1})

    def test_started_day_boundaries_and_historical_prices(self) -> None:
        seat = self.catalog.save(Extra("Seat", Decimal("10")))
        rid = self.rentals.pickup(self.booking(), 50, {self.extra.id: 2, seat.id: 3})
        (model,) = self.catalog.records(Model)
        self.catalog.save(replace(model, daily_rate=Decimal("999")), model)
        self.catalog.save(
            replace(self.extra, unit_price=Decimal("100"), is_active=False), self.extra
        )
        (row,) = self.rentals.rentals()
        lines = self.rentals.lines(rid)
        self.assertEqual(len(lines), 2)
        tick = timedelta(microseconds=1)
        for elapsed, days in [(tick, 1), (24 * HOUR, 1), (24 * HOUR + tick, 2), (48 * HOUR, 2)]:
            bill = charge(row, row.picked_up_at + elapsed, lines)
            self.assertEqual(bill.days, days)
            self.assertEqual(bill.extras, Decimal("54.70"))
            self.assertEqual(bill.base, Decimal("125.50") * days)
        with patch.object(schedule, "now", return_value=row.picked_up_at + 24 * HOUR + tick):
            bill, _ = self.rentals.return_vehicle(row, self.branch, 50)
        self.assertEqual(bill.total, Decimal("305.70"))
        self.assertEqual(self.catalog.history(self.customer)[0].total_charge, bill.total)

    def test_return_guards_and_zero_distance(self) -> None:
        row = self.start_rental()
        with self.assertRaisesRegex(RentalError, "time zone"):
            charge(row, row.due_at.replace(tzinfo=None), [])
        for branch, km in [(self.branch + 1, 100), (self.branch, 99), (self.branch, -1)]:
            with self.assertRaises(RentalError):
                self.rentals.return_vehicle(row, branch, km)
        with patch.object(schedule, "now", return_value=row.picked_up_at):
            with self.assertRaises(RentalError):
                self.rentals.return_vehicle(row, self.branch, 100)
        bill, count = self.rentals.return_vehicle(row, self.branch, 100)
        self.assertEqual((bill.total, count), (Decimal("125.50"), 0))
        self.assertEqual(self.rentals.rentals()[0].return_km, 100)
        with self.assertRaises(RentalError):
            self.rentals.return_vehicle(row, self.branch, 101)

    def test_pickup_checks_full_scheduled_charge_before_conversion(self) -> None:
        self.fixture(self.now - HOUR, self.now + 48 * HOUR)
        (booking,) = self.service.reservations()
        (model,) = self.catalog.records(Model)
        model = self.catalog.save(replace(model, daily_rate=Decimal("4999999999.99")), model)
        with self.assertRaisesRegex(RentalError, "limit"):
            self.rentals.pickup(booking, 100, {self.extra.id: 1})
        self.assertFalse(self.rentals.rentals())
        self.assertEqual(self.service.reservations()[0].status, "confirmed")
        self.assertEqual(self.catalog.records(Vehicle)[0].mileage_km, 0)
        self.rentals.pickup(booking, 100, {})
        with patch.object(schedule, "now", return_value=booking.ends_at):
            bill, _ = self.rentals.return_vehicle(self.rentals.rentals()[0], self.branch, 100)
        self.assertEqual(bill.total, 2 * model.daily_rate)

    def test_late_return_and_rollback(self) -> None:
        row = self.start_rental()
        released = row.due_at + HOUR
        self.reserve(row.due_at, released)
        self.reserve(released, released + HOUR)
        with patch.object(schedule, "now", return_value=released):
            with patch.object(schedule, "flag_delay", side_effect=DatabaseError("fixture")):
                with self.assertRaises(DatabaseError):
                    self.rentals.return_vehicle(row, self.branch, 200)
            self.assertIsNone(self.rentals.rentals()[0].returned_at)
            self.assertEqual(self.catalog.records(Vehicle)[0].mileage_km, 100)
            _, count = self.rentals.return_vehicle(row, self.branch, 200)
        self.assertEqual(count, 1)
        self.assertEqual(self.catalog.records(Vehicle)[0].mileage_km, 200)
        adjacent, affected, _ = self.service.reservations()
        self.assertFalse(adjacent.review_required)
        self.assertTrue(affected.review_required)

    def test_conversion_rollback(self) -> None:
        booking = self.booking()
        with patch.object(repo, "save_lines", side_effect=DatabaseError("fixture")):
            with self.assertRaises(DatabaseError):
                self.rentals.pickup(booking, 100, {self.extra.id: 1})
        self.assertFalse(self.rentals.rentals())
        self.assertEqual(self.service.reservations()[0].status, "confirmed")
        self.assertEqual(self.catalog.records(Vehicle)[0].mileage_km, 0)

    def test_partial_payment_history_and_retry_after_full_settlement(self) -> None:
        row = self.start_rental()
        pay = self.rentals.pay
        with self.assertRaisesRegex(RentalError, "after return"):
            pay(row.id, "1", "cash", uuid4())
        self.rentals.return_vehicle(row, self.branch, 105)
        for amount in ("0", "-1", "NaN", "Infinity", "0.001", "126"):
            with self.assertRaises(RentalError):
                pay(row.id, amount, "cash", uuid4())
        key = uuid4()
        first = pay(row.id, Decimal("50.005"), "cash", key)
        self.assertEqual(first.amount, Decimal("50.01"))
        self.assertEqual(self.rentals.rentals()[0].balance, Decimal("75.49"))
        with self.assertRaises(RentalError):
            pay(row.id, "75.50", "card", uuid4())
        last = pay(row.id, "75,49", "card", uuid4())
        self.assertEqual(pay(row.id, "50.01", "cash", key), first)
        self.assertEqual(pay(row.id, "75.49", "card", last.request_id), last)
        for amount, method in [("50.01", "card"), ("49", "cash")]:
            with self.assertRaisesRegex(RentalError, "different"):
                pay(row.id, amount, method, key)
        final, history = self.rentals.statement(row.id)
        self.assertEqual((final.balance, final.paid), (0, final.total_charge))
        self.assertEqual(history, [last, first])
        self.assertEqual(len(self.rentals.history(row.id)), 2)

    def test_payment_actor_and_revocation(self) -> None:
        booking = self.booking()
        staff = self.accounts.create("desk", "Test desk", "Staff", self.secret)
        login = Accounts(self.session)
        service = Rentals(login)
        with self.assertRaises(AccessDenied):
            service.offer(booking)
        login.login("desk", self.secret)
        rid = service.pickup(booking, 10, {})
        row = service.rentals()[0]
        service.return_vehicle(row, self.branch, 10)
        key = uuid4()
        self.assertEqual(service.pay(rid, "1", "cash", key).recorded_by, staff.id)
        with self.assertRaisesRegex(RentalError, "different"):
            self.rentals.pay(rid, "1", "cash", key)
        self.accounts.edit(staff, staff.username, staff.display_name, staff.role, active=False)
        for call in [
            service.rentals,
            lambda: service.lines(rid),
            lambda: service.history(rid),
            lambda: service.pay(rid, "1", "cash", key),
            lambda: service.pickup(booking, 10, {}),
            lambda: service.return_vehicle(row, self.branch, 10),
        ]:
            with self.assertRaises(AccessDenied):
                call()

    def test_desktop_handover_and_payment(self) -> None:
        self.accounts.create("desk", "Test desk", "Staff", self.secret)
        self.booking()
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.accounts)
            window.show()
            try:
                for username in ("operator", "desk"):
                    window.login.username.setText(username)
                    window.login.password.setText(self.secret)
                    window.login.submit.click()
                    for page in ("Rentals", "Payments", "Extras"):
                        window.nav[page].click()
                        app.processEvents()
                    editor = Editor(window.page, None)
                    editor.name.setText(username + " service")
                    editor.price.setText("25.50")
                    editor.save.click()
                    self.assertTrue(editor.result())
                    window.page.load()
                    window.page.search.setText(username)
                    self.assertEqual(len(window.page.visible), 1)
                    if username == "operator":
                        window.sign_out.click()
                window.nav["Rentals"].click()
                window.page.go.click()
                page = window.page
                page.table.selectRow(0)
                self.assertTrue(page.pickup.isEnabled())
                pickup = Pickup(page, self.rentals, page.visible[0])
                pickup.quantities[self.extra.id].setValue(2)
                pickup.save.click()
                self.assertTrue(pickup.result(), pickup.error.text())
                window.nav["Rentals"].click()
                page = window.page
                row = page.visible[0]
                self.assertEqual(
                    Details(page, self.rentals, row, payments=False).table.rowCount(), 1
                )
                dialog = ReturnVehicle(page, self.rentals, row)
                dialog.branch.setCurrentIndex(0)
                dialog.km.setText("10")
                dialog.save.click()
                self.assertTrue(dialog.result(), dialog.error.text())
                window.nav["Payments"].click()
                page = window.page
                partial = Payment(page, self.rentals, page.visible[0])
                partial.amount.setText("10.00")
                partial.save.click()
                self.assertTrue(partial.result(), partial.error.text())
                page.load()
                page.filter.setCurrentText("Partial")
                self.assertEqual(
                    page.visible[0].balance, row.daily_rate + 2 * self.extra.unit_price - 10
                )
                window.nav["Reports"].click()
                window.page.report.setCurrentText("Outstanding balances")
                self.assertEqual(window.page.table.rowCount(), 1)
                window.nav["Payments"].click()
                page = window.page
                payment = Payment(page, self.rentals, page.visible[0])
                key = payment.request_id
                with patch.object(self.rentals, "pay", side_effect=DatabaseError("test")):
                    payment.save.click()
                self.assertFalse(payment.result())
                payment.save.click()
                self.assertTrue(payment.result(), payment.error.text())
                self.assertIn(key, [p.request_id for p in self.rentals.history(row.id)])
                page.load()
                page.filter.setCurrentText("Paid")
                page.table.selectRow(0)
                self.assertFalse(page.action.isEnabled())
                self.assertEqual(
                    Details(page, self.rentals, page.visible[0], payments=True).table.rowCount(), 2
                )
                window.nav["Reports"].click()
                window.page.report.setCurrentText("Outstanding balances")
                self.assertEqual(window.page.table.rowCount(), 0)
                window.nav["Dashboard"].click()
                self.assertEqual(window.page.values["Outstanding · TRY"].text(), "0.00")
            finally:
                window.close()
                app.processEvents()
