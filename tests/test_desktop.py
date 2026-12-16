"""Exercise the real modal signal paths on rollback-only synthetic data."""

import os
from collections.abc import Callable
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton

from app.db.connection import DatabaseError
from app.services.accounts import AccessDenied, Accounts
from app.services.catalog import Extra
from app.services.rentals import Rentals
from app.ui.admin import UserEditor
from app.ui.catalog import Editor
from app.ui.rentals import Details, Payment, Pickup, ReturnVehicle
from app.ui.window import Window
from tests.test_schedule import HOUR, ScheduleFixture


class DesktopTests(ScheduleFixture):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        self.app = QApplication.instance() or QApplication([])
        self.window = Window(Accounts(self.session))
        self.window.show()
        self.addCleanup(self.app.processEvents)
        self.addCleanup(self.window.close)
        self.app.processEvents()

    def login(self, username: str) -> None:
        form = self.window.login
        form.username.setText(username)
        form.password.setText(self.secret)
        QTest.keyClick(form.password, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIn("Dashboard", self.window.nav)

    def submit_dialog(
        self, button: QPushButton, kind: type[QDialog], fill: Callable[[QDialog], None]
    ) -> None:
        errors = []
        opened = []

        def interact() -> None:
            dialog = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dialog, kind)
                opened.append(kind)
                fill(dialog)
                QTest.mouseClick(dialog.save, Qt.MouseButton.LeftButton)
                self.assertFalse(dialog.isVisible(), dialog.error.text())
            except Exception as exc:  # Propagate assertions outside the Qt callback.
                errors.append(exc)
                if isinstance(dialog, QDialog):
                    dialog.reject()

        QTimer.singleShot(0, interact)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        if errors:
            raise errors[0]
        self.assertEqual(opened, [kind])

    def test_unicode_truncation_does_not_break_login(self) -> None:
        form = self.window.login
        form.username.setText("x" * 63 + chr(0x1F601))
        form.password.setText(self.secret)
        form.submit.click()
        self.assertTrue(form.error.text())
        self.assertFalse(form.password.text())
        self.assertFalse(self.window.nav)
        self.login("operator")

    def test_saved_edit_survives_reload_failure_and_shows_both_outcomes(self) -> None:
        self.login("operator")
        self.window.nav["Fleet"].click()
        page = self.window.page
        page.table.selectRow(0)
        with patch.object(page.catalog, "fleet", side_effect=DatabaseError("Reload failed.")):
            self.submit_dialog(page.change, Editor, lambda d: d.mileage.setText("14"))
        self.assertIn("saved", page.notice.text())
        self.assertIn("Reload failed", page.notice.text())
        self.assertFalse(page.visible)
        page.load()
        self.assertEqual(page.visible[0].mileage_km, 14)

    def test_staff_pickup_return_and_payment_with_intervening_receipt(self) -> None:
        staff = self.accounts.create("desk", "Desk", "Staff", self.secret)
        extra = self.catalog.save(Extra("Test service", Decimal("12.35")))
        self.fixture(self.now - HOUR, self.now + HOUR)
        self.login("desk")
        self.assertNotIn("Administration", self.window.nav)
        self.window.nav["Reservations"].click()
        page = self.window.page
        page.table.selectRow(0)
        self.submit_dialog(page.pickup, Pickup, lambda d: d.quantities[extra.id].setValue(2))
        self.assertEqual(page.visible[0].status, "converted")
        rid = page.visible[0].rental_id
        self.window.nav["Rentals"].click()
        page = self.window.page
        page.table.selectRow(0)

        def finish(dialog: ReturnVehicle) -> None:
            dialog.branch.setCurrentIndex(dialog.branch.findData(self.branch))
            dialog.km.setText("42")

        self.submit_dialog(page.action, ReturnVehicle, finish)
        self.assertEqual(page.visible[0].total_charge, Decimal("150.20"))
        self.window.nav["Payments"].click()
        page = self.window.page
        page.table.selectRow(0)
        service = Rentals(self.accounts)
        service.pay(rid, "50", "Cash", uuid4())
        with patch("app.ui.rentals.Payment") as payment:
            page.action.click()
            payment.assert_not_called()
        self.assertEqual(page.visible[0].balance, Decimal("100.20"))
        page.table.selectRow(0)
        self.submit_dialog(page.action, Payment, lambda d: d.method.setCurrentText("Card"))
        self.assertEqual(page.visible[0].balance, 0)
        row, receipts = service.statement(rid)
        self.assertEqual((row.return_km, row.paid, len(receipts)), (42, Decimal("150.20"), 2))
        self.assertEqual(receipts[0].recorded_by, staff.id)
        self.window.nav["Reports"].click()
        self.assertEqual(self.window.page.table.item(0, 1).text(), "150.20")
        self.window.page.report.setCurrentText("Outstanding balances")
        self.assertEqual(self.window.page.table.rowCount(), 0)
        self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")

    def test_revoked_notes_editor_discards_protected_view(self) -> None:
        self.accounts.upgrade()
        staff = self.accounts.create("desk", "Desk", "Staff", self.secret)
        self.fixture(self.now - HOUR, self.now + HOUR)
        service = Rentals(self.accounts)
        rid = service.pickup(self.service.reservations()[0], 0, {})
        self.login("desk")
        self.window.nav["Rentals"].click()
        page = self.window.page
        page.table.selectRow(0)
        service.save_notes(service.current(rid), "Concurrent edit")

        def revoke(dialog: Details) -> None:
            self.assertEqual(dialog.notes.toPlainText(), "Concurrent edit")
            dialog.notes.setPlainText("Rejected")
            self.accounts.edit(staff, "desk", "Desk", "Staff", active=False)

        self.submit_dialog(page.view, Details, revoke)
        self.assertTrue(self.window.login.isVisible())
        self.assertFalse(self.window.nav)
        self.assertEqual(service.current(rid).internal_notes, "Concurrent edit")

    def test_demoted_admin_loses_editor_and_audit_access(self) -> None:
        user = self.accounts.create("other", "Other", "Admin", self.secret)
        self.login("other")
        self.window.nav["User Management"].click()

        def demote(dialog: UserEditor) -> None:
            dialog.name.setText("Unapproved")
            dialog.username.setText("new")
            dialog.password.setText(self.secret)
            dialog.confirm.setText(self.secret)
            self.accounts.edit(user, "other", "Other", "Staff", active=True)

        self.submit_dialog(self.window.page.add_user, UserEditor, demote)
        self.assertNotIn("User Management", self.window.nav)
        self.assertEqual(len(self.accounts.list_users()), 2)
        self.window.sign_out.click()
        other = next(u for u in self.accounts.list_users() if u.id == user.id)
        admin = self.accounts.edit(other, "other", "Other", "Admin", active=True)
        self.login("other")
        self.window.nav["Administration"].click()
        self.accounts.edit(admin, "other", "Other", "Staff", active=True)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.window.page.upgrade.click()
        self.assertFalse(self.window.nav)
        with self.assertRaises(AccessDenied):
            self.window.accounts.current()
        self.assertEqual(
            self.conn.execute("SELECT max(version) FROM schema_migrations").fetchone(), (1,)
        )
