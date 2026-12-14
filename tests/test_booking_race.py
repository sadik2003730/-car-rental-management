"""Independent Read Committed connections competing for one empty schedule."""

from datetime import timedelta
from uuid import uuid4

from app.repositories import schedule
from app.services.accounts import AccessDenied, Accounts
from app.services.catalog import Catalog, Vehicle
from app.services.schedule import Schedule, ScheduleError
from tests.race_db import RaceFixture


class BookingRaceTests(RaceFixture):
    def setUp(self) -> None:
        with self.connection() as conn:
            catalog = Catalog(self.login(conn))
            self.car = catalog.save(Vehicle(uuid4().hex.upper(), self.branch, self.model, 0)).id
            self.start = schedule.now(conn) + timedelta(days=2)
            self.end = self.start + timedelta(hours=2)

    def reserve(self, actor: Accounts) -> int:
        return Schedule(actor).reserve(self.branch, self.car, self.customer, self.start, self.end)

    def bookings(self) -> list[int]:
        with self.connection() as conn:
            return [r.id for r in schedule.reservations(conn) if r.car_id == self.car]

    def test_reservation_rechecks_after_maintenance_commit(self) -> None:
        with self.connection() as conn:
            other = (
                Catalog(self.login(conn))
                .save(Vehicle(uuid4().hex.upper(), self.branch, self.model, 0))
                .id
            )

        def reserve_after_search(actor: Accounts) -> int:
            service = Schedule(actor)
            cars = service.available(self.branch, self.start, self.end)
            self.assertIn(self.car, [car.id for car in cars])
            service.reserve(self.branch, other, self.customer, self.start, self.end)
            return self.reserve(actor)

        with self.assertRaisesRegex(ScheduleError, "unavailable"):
            self.compete(
                lambda a: Schedule(a).schedule(self.car, self.start, self.end, "Test inspection"),
                reserve_after_search,
            )
        with self.connection() as conn:
            self.assertEqual(len(schedule.maintenance(conn, self.car)), 1)
        self.assertFalse(self.bookings())

    def test_competing_reservation_waits_for_first_to_roll_back(self) -> None:
        _, winner = self.compete(self.reserve, self.reserve, rollback=True)
        self.assertEqual(self.bookings(), [winner])

    def test_competing_reservations_only_one_commits(self) -> None:
        with self.assertRaisesRegex(ScheduleError, "unavailable"):
            self.compete(self.reserve, self.reserve)
        self.assertEqual(len(self.bookings()), 1)

    def test_concurrent_deactivations_keep_one_admin(self) -> None:
        with self.connection() as conn:
            accounts = self.login(conn)
            operator = accounts.current()
            backup = accounts.create("backup", "Test backup", "Admin", self.secret)
        with self.assertRaisesRegex(AccessDenied, "active Admin"):
            self.compete(
                lambda a: a.edit(
                    backup, backup.username, backup.display_name, "Admin", active=False
                ),
                lambda a: a.edit(
                    operator, operator.username, operator.display_name, "Admin", active=False
                ),
            )
        with self.connection() as conn:
            users = self.login(conn).list_users()
            self.assertEqual(
                [u.id for u in users if u.role == "Admin" and u.is_active], [operator.id]
            )
