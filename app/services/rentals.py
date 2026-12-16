"""Pickup, return and receipt transactions for OPS-05 through OPS-07."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from app.db.connection import DuplicateRequest
from app.repositories import migrations, schedule
from app.repositories import rentals as repo
from app.repositories.rentals import Line, Receipt, Rental, Terms
from app.services.accounts import Accounts
from app.services.catalog import CatalogError, Extra, money
from app.services.schedule import ISTANBUL, Reservation


class RentalError(Exception):
    """A correctable rental or payment error."""


@dataclass(frozen=True)
class Offer:
    terms: Terms
    extras: list[Extra]


@dataclass(frozen=True)
class Charge:
    days: int
    base: Decimal
    extras: Decimal
    total: Decimal


def _total(base: Decimal, extras: Decimal) -> Decimal:
    total = base + extras
    if total > Decimal("9999999999.99"):
        raise RentalError("The charge exceeds the TRY limit. Check the duration, rate and extras.")
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _started_days(pickup: datetime, end: datetime) -> int:
    if pickup.utcoffset() is None or end.utcoffset() is None:
        raise RentalError("Pickup and return times must include a time zone.")
    elapsed = end.astimezone(UTC) - pickup.astimezone(UTC)
    if elapsed <= timedelta():
        raise RentalError("Return must be later than pickup.")
    days, part = divmod(elapsed, timedelta(days=1))
    return days + int(bool(part))


def charge(rental: Rental, returned_at: datetime, lines: list[Line]) -> Charge:
    days = _started_days(rental.picked_up_at, returned_at)
    base = days * rental.daily_rate
    extras = sum((item.unit_price * item.quantity for item in lines), Decimal("0.00"))
    return Charge(days, base, extras, _total(base, extras))


def _mileage(km: int, minimum: int) -> None:
    if type(km) is not int or not minimum <= km <= 2147483647:
        raise RentalError(f"Enter whole kilometers of at least {minimum}.")


def _match(receipt: Receipt, rental_id: int, amount: Decimal, method: str, actor: int) -> Receipt:
    if (receipt.rental_id, receipt.amount, receipt.method, receipt.recorded_by) != (
        rental_id,
        amount,
        method,
        actor,
    ):
        raise RentalError("This request ID belongs to a different payment. Check history.")
    return receipt


class Rentals:
    def __init__(self, accounts: Accounts) -> None:
        self.accounts = accounts

    def offer(self, booking: Reservation) -> Offer:
        with self.accounts.operation() as conn:
            terms = repo.terms(conn, booking.id, booking.car_id)
            if not terms:
                raise RentalError("The reservation is no longer confirmed.")
            return Offer(terms, repo.active_extras(conn))

    def pickup(
        self,
        booking: Reservation,
        km: int,
        quantities: dict[int, int],
        *,
        offer: Offer | None = None,
    ) -> int:
        with self.accounts.operation() as conn:
            car = booking.car_id
            branch = schedule.lock_car(conn, car)
            current = schedule.lock_booking(conn, booking.id, car)
            if not current:
                raise RentalError("Only a confirmed reservation can be picked up once.")
            original, start, due, review = current
            if review:
                raise RentalError("Resolve the reservation review before pickup.")
            if any(
                type(k) is not int or k <= 0 or type(q) is not int or not 1 <= q <= 2147483647
                for k, q in quantities.items()
            ):
                raise RentalError("Select a positive whole quantity for each extra.")
            terms = repo.terms(conn, booking.id, car)
            extras = repo.active_extras(conn, sorted(quantities))
            if not terms or branch != original:
                raise RentalError("Check the reserved vehicle and pickup branch.")
            if len(extras) != len(quantities):
                raise RentalError("An extra is missing or inactive. Reopen pickup.")
            if offer and (
                terms != offer.terms or extras != [e for e in offer.extras if e.id in quantities]
            ):
                raise RentalError("Pickup details or prices changed. Reopen pickup to review.")
            now = schedule.now(conn)
            if not start <= now < due:
                raise RentalError("Pickup is allowed only during the reserved interval.")
            if terms.license_expires_on < now.astimezone(ISTANBUL).date():
                raise RentalError("The customer's driving license has expired.")
            _mileage(km, terms.mileage_km)
            if repo.has_open_rental(conn, car) or not schedule.available(
                conn, original, now, due, car_id=car, exclude_booking=booking.id
            ):
                raise RentalError("Vehicle unavailable. Check open rentals and maintenance.")
            _total(
                _started_days(now, due) * terms.daily_rate,
                sum((e.unit_price * quantities[e.id] for e in extras), Decimal(0)),
            )
            rental_id = repo.convert(conn, booking.id, car, now, km, terms.daily_rate)
            if rental_id is None:
                raise RentalError("Reservation changed. Refresh before pickup.")
            repo.set_mileage(conn, car, km)
            if extras:
                repo.save_lines(conn, rental_id, extras, quantities)
            return rental_id

    def rentals(self) -> list[Rental]:
        with self.accounts.operation() as conn:
            return repo.rentals(conn)

    def current(self, rental_id: int) -> Rental:
        with self.accounts.operation() as conn:
            rows = repo.rentals(conn, rental_id)
            if len(rows) != 1 or rows[0].id != rental_id:
                raise RentalError("Rental not found. Refresh the list.")
            return rows[0]

    def save_notes(self, row: Rental, text: str) -> None:
        with self.accounts.operation() as conn:
            if migrations.version(conn) < 2:
                raise RentalError("Ask an Admin to apply the rental notes upgrade.")
            schedule.lock_car(conn, row.car_id)
            if not repo.lock_rental(conn, row.id, row.car_id) or not repo.update_notes(
                conn, row, text.strip() or None
            ):
                raise RentalError("Rental closed or notes changed. Refresh and try again.")

    def lines(self, rental_id: int) -> list[Line]:
        with self.accounts.operation() as conn:
            return repo.lines(conn, rental_id)

    def return_vehicle(self, rental: Rental, branch_id: int, km: int) -> tuple[Charge, int]:
        with self.accounts.operation() as conn:
            car = rental.car_id
            schedule.lock_car(conn, car)
            schedule.lock_confirmed(conn, car)
            if not repo.lock_rental(conn, rental.id, car):
                raise RentalError("Rental not found. Refresh the list.")
            (current,) = repo.rentals(conn, rental.id)
            if current.returned_at:
                raise RentalError("This vehicle has already been returned.")
            if branch_id != current.branch_id:
                raise RentalError(f"Return the vehicle to its pickup branch ({current.branch}).")
            _mileage(km, max(current.pickup_km, current.mileage_km))
            now = schedule.now(conn)
            bill = charge(current, now, repo.lines(conn, current.id))
            if not repo.close(conn, current.id, now, km, bill.total):
                raise RentalError("Rental changed. Refresh the list.")
            repo.set_mileage(conn, car, km)
            affected = 0
            if now > current.due_at:
                affected = schedule.flag_delay(conn, car, current.due_at, now)
            return bill, affected

    def history(self, rental_id: int) -> list[Receipt]:
        with self.accounts.operation() as conn:
            return repo.receipts(conn, rental_id)

    def statement(self, rental_id: int) -> tuple[Rental, list[Receipt]]:
        with self.accounts.operation() as conn:
            # Keep the displayed balance and history consistent with concurrent payments.
            if not repo.lock_rental(conn, rental_id):
                raise RentalError("Rental not found.")
            (current,) = repo.rentals(conn, rental_id)
            return current, repo.receipts(conn, rental_id)

    def pay(self, rental_id: int, amount: str | Decimal, method: str, request_id: UUID) -> Receipt:
        try:
            with self.accounts.operation_as_user() as (conn, actor):
                if not isinstance(request_id, UUID):
                    raise RentalError("A valid payment request ID is required.")
                if not isinstance(method, str) or not method.strip() or not method.isprintable():
                    raise RentalError("Choose a payment method.")
                method = method.strip()
                try:
                    amount = money(amount, "payment")
                except CatalogError as exc:
                    raise RentalError(str(exc)) from None
                if not repo.lock_rental(conn, rental_id):
                    raise RentalError("Rental not found.")
                # The winning payment may have exhausted the balance while we waited.
                prior = repo.receipt(conn, request_id)
                if prior:
                    return _match(prior, rental_id, amount, method, actor)
                (current,) = repo.rentals(conn, rental_id)
                if current.balance is None:
                    raise RentalError("Payments are accepted only after return.")
                if amount > current.balance:
                    raise RentalError(f"Payment exceeds the balance of {current.balance:.2f} TRY.")
                return repo.add_receipt(conn, rental_id, amount, method, actor, request_id)
        except DuplicateRequest:
            # Different rentals can race on a global UUID. Reconcile after rollback.
            with self.accounts.operation_as_user() as (conn, actor):
                prior = repo.receipt(conn, request_id)
                if not prior:
                    raise
                return _match(prior, rental_id, amount, method, actor)
