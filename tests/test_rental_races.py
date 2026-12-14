"""Pickup, cancellation and payment races."""

from uuid import uuid4

from app.repositories import schedule
from app.services.accounts import Accounts
from app.services.catalog import Catalog, Vehicle
from app.services.rentals import RentalError, Rentals
from app.services.schedule import Reservation, Schedule, ScheduleError
from tests.race_db import RaceFixture


class RentalRaces(RaceFixture):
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
