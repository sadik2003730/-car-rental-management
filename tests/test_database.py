"""Integration tests use only the test target. Each fixture is rolled back."""

import os
import secrets
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from uuid import uuid4

from psycopg import Connection
from PyQt6.QtWidgets import QApplication

from app.db.connection import Database, DatabaseError, translate_errors
from app.repositories import accounts as repo
from app.repositories import migrations
from app.services.accounts import AccessDenied, AccountError, Accounts, bootstrap
from app.ui.admin import UserEditor
from app.ui.window import Window
from scripts import create_admin
from scripts.setup_db import setup


class TestSession:
    """Use savepoints for service calls inside one rollback-only test transaction."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn

    @contextmanager
    def transaction(self, *, snapshot: bool = False) -> Iterator[Connection]:
        # Savepoints inherit the outer isolation level. Independent readers use RaceFixture.
        with translate_errors(), self.conn.transaction():
            yield self.conn


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = Database.load("test")
        self.conn = self.enterContext(self.db.transaction())
        self.assertEqual(self.conn.info.dbname, "car_rental_test")
        self.enterContext(self.conn.transaction(force_rollback=True))
        self.session = TestSession(self.conn)
        self.service = Accounts(self.session)
        self.secret = secrets.token_urlsafe(24)

    def sign_in(self) -> None:
        bootstrap(self.session, "operator", "Test Operator", self.secret)
        self.service.login("OPERATOR", self.secret)

    def test_installed_baseline_and_replay(self) -> None:
        self.assertIn("already", setup(self.db))
        self.assertEqual(
            self.conn.execute("SELECT version,name FROM schema_migrations").fetchall(),
            [(1, "baseline")],
        )
        self.assertEqual(
            self.conn.execute(
                """SELECT count(*),count(*) FILTER (WHERE column_name='internal_notes')
               FROM information_schema.columns c JOIN information_schema.tables t
                 USING (table_schema,table_name)
               WHERE table_schema='rental' AND table_type='BASE TABLE'"""
            ).fetchone(),
            (87, 0),
        )
        self.assertEqual(
            self.conn.execute(
                """SELECT count(*) FROM pg_constraint
               WHERE connamespace='rental'::regnamespace AND contype='f'"""
            ).fetchone()[0],
            15,
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT count(*) FROM admin_audit_log WHERE action='setup'"
            ).fetchone()[0],
            1,
        )

    def test_protection_check_rejects_drift_without_disabling_triggers(self) -> None:
        migrations.check_protections(self.conn)
        simulated = MagicMock()
        for column, value in enumerate((16, 59, 14, 68, False, "replica")):
            counts = [17, 60, 15, 69, True, "origin"]
            counts[column] = value
            simulated.execute.return_value.fetchone.return_value = tuple(counts)
            with self.subTest(column=column), self.assertRaisesRegex(DatabaseError, "protections"):
                migrations.check_protections(simulated)
        with patch.object(migrations, "check_protections", side_effect=DatabaseError("drift")):
            self.sign_in()
            with self.assertRaisesRegex(DatabaseError, "drift"):
                self.service.upgrade()
        self.assertEqual(migrations.version(self.conn), 1)

    def test_rollback_and_constraints(self) -> None:
        with self.assertRaises(DatabaseError), self.db.transaction() as conn:
            conn.execute("INSERT INTO extras(name,unit_price) VALUES ('Rollback item',0)")
            conn.execute(
                "INSERT INTO cars(branch_id,model_id,plate,mileage_km) VALUES (-1,-1,'X',0)"
            )
        self.assertIsNone(
            self.conn.execute("SELECT id FROM extras WHERE name='Rollback item'").fetchone()
        )
        for amount in ("NaN", "Infinity", "-1"):
            with self.assertRaises(DatabaseError), self.session.transaction() as conn:
                conn.execute("INSERT INTO extras(name,unit_price) VALUES ('Bad',%s)", (amount,))
        with self.assertRaises(DatabaseError), self.session.transaction() as conn:
            conn.execute("UPDATE admin_audit_log SET outcome='failed' WHERE action='setup'")

    def test_bootstrap_login_logout(self) -> None:
        self.sign_in()
        with self.assertRaises(AccessDenied):
            bootstrap(self.session, "other", "Other", self.secret)
        self.assertEqual(self.service.current().role, "Admin")
        self.service.logout()
        with self.assertRaises(AccessDenied):
            self.service.list_users()
        for username in ("operator", "missing"):
            with self.assertRaises(AccountError):
                self.service.login(username, secrets.token_urlsafe())
        with self.assertRaises(AccessDenied):
            self.service.current()

    def test_interactive_bootstrap_confirmation(self) -> None:
        # Substitute only the test session, never open a development connection.
        with (
            patch.object(create_admin.Database, "load", return_value=self.session),
            patch.object(TestSession, "name", "car_rental_test", create=True),
            patch("scripts.create_admin.sys.stdin.isatty", return_value=True),
            patch("builtins.input", side_effect=["operator", "Test Operator"] * 2),
            patch(
                "scripts.create_admin.getpass",
                side_effect=[self.secret, "", self.secret, self.secret],
            ),
            patch("builtins.print"),
        ):
            with self.assertRaisesRegex(SystemExit, "match"):
                create_admin.main()
            self.assertFalse(repo.exists(self.conn))
            create_admin.main()
        self.assertEqual(self.service.login("operator", self.secret).role, "Admin")

    def test_access_management_and_audit(self) -> None:
        self.sign_in()
        staff = Accounts(self.session)
        user = self.service.create("desk", "Test Desk", "Staff", self.secret)
        staff.login("desk", self.secret)
        for call in [
            staff.list_users,
            staff.audit,
            lambda: staff.create("new", "New", "Admin", self.secret),
            lambda: staff.edit(user, "desk", "Test", "Admin", active=True),
        ]:
            with self.assertRaises(AccessDenied):
                call()
        promoted = self.service.edit(user, "agent", "Agent", "Admin", active=True)
        self.assertEqual(len(staff.list_users()), 2)
        with self.assertRaises(AccountError):
            self.service.edit(user, "desk", "Out of date", "Staff", active=True)
        disabled = self.service.edit(promoted, "agent", "Agent", "Staff", active=False)
        with self.assertRaises(AccessDenied):
            staff.audit()
        with self.assertRaises(AccountError):
            staff.login("agent", self.secret)
        self.service.edit(disabled, "agent", "Agent", "Staff", active=True)
        self.assertEqual(staff.login("agent", self.secret).role, "Staff")
        events = self.service.audit()
        self.assertTrue(
            {"bootstrap", "create_user", "edit_user", "set_role", "set_active"}
            <= {e.action for e in events if e.outcome == "success"}
        )
        self.assertIn("denied", {e.outcome for e in events})
        self.assertTrue(self.secret not in repr(events) and "$argon2" not in repr(events))

    def test_last_admin_and_unique_username(self) -> None:
        self.sign_in()
        me = self.service.current()
        for role, active in (("Staff", True), ("Admin", False)):
            with self.assertRaises(AccessDenied):
                self.service.edit(me, me.username, me.display_name, role, active=active)
        with self.assertRaisesRegex(DatabaseError, "username"):
            self.service.create("Operator", "Other", "Staff", self.secret)
        self.assertEqual(self.service.list_users(), [me])
        self.service.create("backup", "Backup", "Admin", self.secret)
        self.service.edit(me, me.username, me.display_name, "Staff", active=True)
        with self.assertRaises(AccessDenied):
            self.service.audit()

    def test_create_preflight_failures_are_audited(self) -> None:
        self.sign_in()
        with self.assertRaises(AccountError):
            self.service.create("desk", "Desk", "Staff", "")
        self.assertEqual(len(self.service.list_users()), 1)
        user = self.service.create("desk", "Desk", "Staff", self.secret)
        staff = Accounts(self.session)
        staff.login("desk", self.secret)
        self.service.edit(user, user.username, user.display_name, user.role, active=False)
        with self.assertRaises(AccessDenied):
            staff.create("another", "Desk", "Staff", self.secret)
        events = [e for e in self.service.audit() if e.action == "create_user"]
        self.assertEqual(
            [(e.actor, e.outcome, e.target) for e in events],
            [
                ("desk", "denied", None),
                ("operator", "success", "desk"),
                ("operator", "failed", None),
            ],
        )

    def test_audit_failure_rolls_back_user(self) -> None:
        self.sign_in()
        with patch.object(repo, "record", side_effect=DatabaseError("unavailable")):
            with self.assertRaises(DatabaseError):
                self.service.create("rollback", "Test", "Staff", self.secret)
        self.assertEqual(len(self.service.list_users()), 1)

    def test_desktop_account_workflow(self) -> None:
        bootstrap(self.session, "operator", "Test Operator", self.secret)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
            window = Window(self.service)
            window.show()
            app.processEvents()
            try:
                self.assertTrue(window.login.isVisible())
                window.login.username.setText("operator")
                window.login.password.setText(self.secret)
                window.login.submit.click()
                self.assertEqual(len(window.nav), 11)
                window.nav["User Management"].click()
                editor = UserEditor(window, self.service, None)
                editor.username.setText("staff")
                editor.name.setText("Test Staff")
                editor.password.setText(self.secret)
                editor.confirm.setText(self.secret)
                editor.save.click()
                self.assertTrue(editor.result())
                window.page.refresh.click()
                self.assertEqual(window.page.table.rowCount(), 2)
                window.page.search.setText("staff")
                self.assertTrue(window.page.table.isRowHidden(0))
                editor = UserEditor(window, self.service, window.page.people[1])
                editor.name.setText("New name")
                editor.save.click()
                self.assertTrue(editor.result())
                window.nav["Administration"].click()
                self.assertEqual(window.page.table.item(0, 2).text(), "Edit User")
                window.sign_out.click()
                window.login.username.setText("staff")
                window.login.password.setText(self.secret)
                window.login.submit.click()
                self.assertEqual(len(window.nav), 9)
                self.assertNotIn("Administration", window.nav)
                self.assertNotIn("User Management", window.nav)
                self.assertEqual(window.user.display_name, "New name")
                window.sign_out.click()
                with self.assertRaises(AccessDenied):
                    self.service.current()
            finally:
                window.close()
                app.processEvents()

    def test_independent_writers_serialize(self) -> None:
        repo.serialize(self.conn)
        with self.db.transaction() as other:
            self.assertFalse(
                other.execute("SELECT pg_try_advisory_xact_lock(454, 2)").fetchone()[0]
            )

    def test_booking_integrity_and_reporting(self) -> None:
        self.sign_in()
        c = self.conn
        c.execute("INSERT INTO branches(code,name,address) VALUES ('HQ','Test','Test')")
        c.execute("""INSERT INTO car_models(make,model_name,model_year,daily_rate)
                     VALUES ('Demo','Model',2026,900)""")
        c.execute("""INSERT INTO customers(full_name,phone,license_number,license_expires_on)
                     VALUES ('Test','000','TEST',current_date + 365)""")
        c.execute("""INSERT INTO cars(branch_id, model_id,plate,mileage_km)
                     SELECT b.id,m.id,'DEMO',100 FROM branches b CROSS JOIN car_models m
                     WHERE b.code='HQ' AND m.make='Demo'""")
        booking = """INSERT INTO reservations(car_id, customer_id, branch_id, created_at,
                                              starts_at, ends_at)
                   SELECT c.id,u.id,c.branch_id, now()-interval '4 days',
                          now()-interval '3 days',now()-interval '2 days'
                   FROM cars c CROSS JOIN customers u WHERE plate='DEMO' AND license_number='TEST'
                   RETURNING id"""
        bid = c.execute(booking).fetchone()[0]
        with self.assertRaises(DatabaseError), self.session.transaction():
            c.execute(booking)
        with self.assertRaises(DatabaseError), self.session.transaction():
            c.execute(
                """INSERT INTO maintenance_records(car_id,starts_at,ends_at,description)
                         SELECT car_id,starts_at,ends_at,'Conflict'
                         FROM reservations WHERE id=%s""",
                (bid,),
            )
        with self.assertRaises(DatabaseError), self.session.transaction():
            c.execute("UPDATE reservations SET status='converted' WHERE id=%s", (bid,))
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        c.execute("UPDATE reservations SET status='converted' WHERE id=%s", (bid,))
        rid = c.execute(
            """INSERT INTO rentals(reservation_id,car_id,picked_up_at,due_at,
                                             pickup_km,daily_rate)
                         SELECT id,car_id,starts_at,ends_at,100,900 FROM reservations
                         WHERE id=%s RETURNING id""",
            (bid,),
        ).fetchone()[0]
        c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        self.assertIsNotNone(
            c.execute("SELECT 1 FROM overdue_rentals WHERE rental_id=%s", (rid,)).fetchone()
        )
        with self.assertRaises(DatabaseError), self.session.transaction():
            c.execute("UPDATE rentals SET returned_at=due_at WHERE id=%s", (rid,))
        c.execute(
            "UPDATE rentals SET returned_at=due_at,return_km=100,total_charge=900 WHERE id=%s",
            (rid,),
        )
        receipt = """INSERT INTO payments(rental_id,amount,method,recorded_by,request_id)
                   VALUES (%s,%s,'cash',%s,%s)"""
        actor = self.service.current().id
        key = uuid4()
        c.execute(receipt, (rid, 400, actor, key))
        for amount, request in [(400, key), (501, uuid4())]:
            with self.assertRaises(DatabaseError), self.session.transaction():
                c.execute(receipt, (rid, amount, actor, request))
        self.assertEqual(
            c.execute("SELECT balance FROM rental_balances WHERE rental_id=%s", (rid,)).fetchone()[
                0
            ],
            500,
        )
        self.assertEqual(c.execute("SELECT sum(revenue) FROM monthly_revenue").fetchone()[0], 400)
        self.assertEqual(c.execute("SELECT sum(pickup_count) FROM popular_models").fetchone()[0], 1)
        self.assertEqual(
            c.execute("SELECT sum(pickup_count) FROM branch_activity").fetchone()[0], 1
        )
