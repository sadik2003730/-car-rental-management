"""DDL-02 on car_rental_test, rolled back with the temporary application identities."""

import os
from unittest.mock import patch
from uuid import uuid4

from PyQt6.QtWidgets import QApplication

from app.db.connection import DatabaseError
from app.repositories import accounts as users
from app.repositories import migrations
from app.services.accounts import AccessDenied, Accounts
from app.services.rentals import RentalError, Rentals
from app.ui.admin import UpgradeDialog
from app.ui.rentals import Details
from tests.test_schedule import HOUR, ScheduleFixture


class UpgradeTests(ScheduleFixture):
    def test_upgrade_preserves_history_views_and_notes(self) -> None:
        self.fixture(self.now - HOUR, self.now + HOUR)
        rentals = Rentals(self.accounts)
        rid = rentals.pickup(self.service.reservations()[0], 10, {})
        self.conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        before = rentals.rentals()
        self.assertEqual(migrations.version(self.conn), 1)
        self.assertTrue(self.accounts.upgrade())
        self.assertFalse(self.accounts.upgrade())
        self.assertEqual(migrations.version(self.conn), 2)
        self.assertEqual(rentals.rentals(), before)
        self.assertEqual(
            self.conn.execute(
                """SELECT m.applied_by,e.actor_id,e.outcome FROM schema_migrations m
               JOIN admin_audit_log e ON e.schema_version=m.version
               WHERE m.version=2 AND e.action='upgrade'"""
            ).fetchall(),
            [(self.accounts.current().id, self.accounts.current().id, "success")],
        )
        self.assertEqual(
            self.conn.execute(
                """SELECT (SELECT sum(pickup_count) FROM popular_models),
                      (SELECT sum(pickup_count) FROM branch_activity),
                      (SELECT count(*) FROM overdue_rentals),
                      (SELECT count(*) FROM rental_balances),
                      (SELECT count(*) FROM monthly_revenue)"""
            ).fetchone(),
            (1, 1, 0, 0, 0),
        )
        self.assertIsNone(before[0].internal_notes)
        rentals.save_notes(before[0], "  Check tire pressure  ")
        with self.assertRaises(RentalError):
            rentals.save_notes(before[0], "Stale")
        row = rentals.rentals()[0]
        self.assertEqual(row.internal_notes, "Check tire pressure")
        rentals.return_vehicle(row, self.branch, 11)
        with self.assertRaises(RentalError):
            rentals.save_notes(row, "Closed")
        rentals.pay(rid, "1", "cash", uuid4())
        self.assertEqual(rentals.rentals()[0].internal_notes, row.internal_notes)
        self.assertEqual(self.conn.execute("SELECT revenue FROM monthly_revenue").fetchone()[0], 1)

    def test_denied_and_failed_are_audited_without_schema_change(self) -> None:
        self.accounts.create("desk", "Test Desk", "Staff", self.secret)
        staff = Accounts(self.session)
        staff.login("desk", self.secret)
        with self.assertRaises(AccessDenied):
            staff.upgrade()
        self.assertEqual(migrations.version(self.conn), 1)
        record = users.record

        def fail_success(*args: object, **kwargs: object) -> None:
            if len(args) == 4:
                raise DatabaseError("Test audit failure")
            record(*args, **kwargs)

        with (
            patch.object(users, "record", side_effect=fail_success),
            self.assertRaises(DatabaseError),
        ):
            self.accounts.upgrade()
        self.assertEqual(migrations.version(self.conn), 1)
        self.assertEqual(
            {(e.outcome, e.schema_version) for e in self.accounts.audit() if e.action == "upgrade"},
            {("failed", 2), ("denied", 2)},
        )

    def test_private_prompt_and_notes_editor(self) -> None:
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            prompt = UpgradeDialog(Accounts(self.session), "car_rental_test")
            prompt.username.setText("operator")
            prompt.password.setText(self.secret)
            prompt.apply()
            self.assertTrue(prompt.result(), prompt.error.text())
            self.assertFalse(prompt.password.text())
            self.fixture(self.now - HOUR, self.now + HOUR)
            rentals = Rentals(self.accounts)
            rentals.pickup(self.service.reservations()[0], 0, {})
            dialog = Details(prompt, rentals, rentals.rentals()[0], payments=False)
            dialog.notes.setPlainText("Example")
            dialog.save.click()
            self.assertTrue(dialog.result(), dialog.error.text())
            self.assertEqual(rentals.rentals()[0].internal_notes, "Example")
            app.processEvents()
