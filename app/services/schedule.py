"""Availability, reservation review and maintenance (OPS-03, OPS-04, OPS-08)."""

from datetime import datetime
from zoneinfo import ZoneInfo

from psycopg import Connection

from app.repositories import schedule as repo
from app.repositories.schedule import AvailableCar, Maintenance, Reservation
from app.services.accounts import Accounts

ISTANBUL = ZoneInfo("Europe/Istanbul")


class ScheduleError(Exception):
    """A correctable scheduling conflict or invalid selection."""


def _interval(start: datetime, end: datetime, now: datetime) -> None:
    if any(not isinstance(t, datetime) or t.utcoffset() is None for t in (start, end)):
        raise ScheduleError("Enter a date, time and time zone for both endpoints.")
    if end <= start:
        raise ScheduleError("End must be later than start.")
    if start < now:
        raise ScheduleError("Choose a start time in the future.")


def _lock(conn: Connection, car_id: int) -> int:
    branch = repo.lock_car(conn, car_id)
    if branch is None:
        raise ScheduleError("Select an existing vehicle. Refresh and try again.")
    return branch


def _check(
    conn: Connection,
    branch_id: int,
    car_id: int,
    start: datetime,
    end: datetime,
    *,
    model_id: int | None = None,
    exclude_booking: int | None = None,
) -> None:
    # This statement must start after the vehicle lock, even when the calendar was empty.
    if not repo.available(
        conn, branch_id, start, end, model_id, car_id=car_id, exclude_booking=exclude_booking
    ):
        raise ScheduleError("Vehicle unavailable at this branch. Check availability again.")


class Schedule:
    def __init__(self, accounts: Accounts) -> None:
        self.accounts = accounts

    def available(
        self, branch_id: int, start: datetime, end: datetime, model_id: int | None = None
    ) -> list[AvailableCar]:
        with self.accounts.operation() as conn:
            if not branch_id:
                raise ScheduleError("Choose a branch first.")
            _interval(start, end, repo.now(conn))
            return repo.available(conn, branch_id, start, end, model_id)

    def reserve(
        self,
        branch_id: int,
        car_id: int,
        customer_id: int,
        start: datetime,
        end: datetime,
        *,
        model_id: int | None = None,
    ) -> int:
        with self.accounts.operation() as conn:
            if not customer_id:
                raise ScheduleError("Select an existing customer.")
            _lock(conn, car_id)
            _interval(start, end, repo.now(conn))
            _check(conn, branch_id, car_id, start, end, model_id=model_id)
            return repo.book(conn, car_id, branch_id, customer_id, start, end)

    def reservations(self) -> list[Reservation]:
        with self.accounts.operation() as conn:
            return repo.reservations(conn)

    def cancel(self, booking: Reservation) -> None:
        with self.accounts.operation() as conn:
            _lock(conn, booking.car_id)
            if not repo.lock_booking(conn, booking.id, booking.car_id) or not repo.cancel(
                conn, booking.id
            ):
                raise ScheduleError("Only confirmed reservations can be cancelled. Refresh first.")

    def reconfirm(self, booking: Reservation) -> None:
        with self.accounts.operation() as conn:
            _lock(conn, booking.car_id)
            current = repo.lock_booking(conn, booking.id, booking.car_id)
            if not current or not current[3]:
                raise ScheduleError("Only flagged reservations can be reconfirmed after release.")
            branch, start, end, _ = current
            now = repo.now(conn)
            if end <= now:
                raise ScheduleError("This reservation expired. Cancel it and book again.")
            _check(conn, branch, booking.car_id, max(start, now), end, exclude_booking=booking.id)
            if not repo.clear_review(conn, booking.id):
                raise ScheduleError("Reservation changed or expired. Refresh the list.")

    def maintenance(self, car_id: int | None = None) -> list[Maintenance]:
        with self.accounts.operation() as conn:
            return repo.maintenance(conn, car_id)

    def schedule(
        self,
        car_id: int,
        start: datetime,
        end: datetime,
        description: str,
        *,
        branch_id: int | None = None,
        model_id: int | None = None,
    ) -> int:
        with self.accounts.operation() as conn:
            description = description.strip()
            if not description or not description.isprintable():
                raise ScheduleError("Enter a maintenance description.")
            branch = _lock(conn, car_id)
            if branch_id is not None and branch_id != branch:
                raise ScheduleError(
                    "Vehicle moved to a different branch. Check availability again."
                )
            _interval(start, end, repo.now(conn))
            _check(conn, branch, car_id, start, end, model_id=model_id)
            return repo.schedule(conn, car_id, start, end, description)

    def complete(self, work: Maintenance, notes: str = "") -> int:
        """Record the actual release and return the number of affected bookings."""
        with self.accounts.operation() as conn:
            _lock(conn, work.car_id)
            current = repo.lock_work(conn, work.id, work.car_id)
            if not current:
                raise ScheduleError("Maintenance already completed or missing. Refresh the list.")
            start, due = current
            released = repo.now(conn)
            if released < start:
                raise ScheduleError("Maintenance has not started yet.")
            if not repo.finish(conn, work.id, released, notes.strip() or None):
                raise ScheduleError("Maintenance changed. Refresh the list.")
            if released > due:
                return repo.flag_delay(conn, work.car_id, due, released)
            return 0
