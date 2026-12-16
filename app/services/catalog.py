"""Operational access and validation for OPS-01, OPS-02 and OPS-06."""

import re
from dataclasses import replace
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from psycopg import Connection

from app.repositories import catalog as repo
from app.repositories.catalog import Branch, Customer, Extra, History, Model, Record, Vehicle
from app.services.accounts import Accounts


class CatalogError(Exception):
    """A correctable input or stale record error."""


def license_expired(customer: Customer) -> bool:
    return customer.license_expires_on < datetime.now(ZoneInfo("Europe/Istanbul")).date()


def money(value: str | Decimal, field: str, *, allow_zero: bool = False) -> Decimal:
    minimum = Decimal("0.00" if allow_zero else "0.01")
    try:
        if isinstance(value, str):
            value = value.strip().replace(",", ".")
            if not re.fullmatch(r"\d+(?:\.\d+)?", value):
                raise InvalidOperation
            value = Decimal(value)
        if not isinstance(value, Decimal) or not value.is_finite():
            raise InvalidOperation
        amount = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if value >= 0 and minimum <= amount <= Decimal("9999999999.99"):
            return amount
    except InvalidOperation, TypeError, ValueError:
        pass
    raise CatalogError(f"Enter a {field} from {minimum} to 9999999999.99 TRY.")


def daily_rate(value: str | Decimal) -> Decimal:
    return money(value, "daily rate")


def _required(value: str, field: str) -> str:
    value = value.strip()
    if not value or not value.isprintable():
        raise CatalogError(f"Enter a valid {field}.")
    return value


def _identifier(value: str, field: str) -> str:
    text = _required(value, field)
    if not any(c.isalnum() for c in text):
        raise CatalogError(f"The {field} must include a letter or digit.")
    return text.upper()


def _phone(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"\+?[\d ().-]+", value) or not 7 <= sum(c.isdigit() for c in value) <= 15:
        raise CatalogError("Enter a phone number with 7–15 digits.")
    return value


def _validate(item: Record) -> Record:
    if isinstance(item, Extra):
        if not isinstance(item.is_active, bool):
            raise CatalogError("Select a valid service status.")
        return replace(
            item,
            name=_required(item.name, "service name"),
            unit_price=money(item.unit_price, "unit price", allow_zero=True),
        )
    if isinstance(item, Branch):
        phone = (item.phone or "").strip()
        return replace(
            item,
            code=_identifier(item.code, "branch code"),
            name=_required(item.name, "branch name"),
            address=_required(item.address, "address"),
            phone=_phone(phone) if phone else None,
        )
    if isinstance(item, Model):
        if type(item.model_year) is not int or not 1000 <= item.model_year <= 9999:
            raise CatalogError("Enter a four-digit model year.")
        return replace(
            item,
            make=_required(item.make, "make"),
            model_name=_required(item.model_name, "model name"),
            daily_rate=daily_rate(item.daily_rate),
        )
    if isinstance(item, Vehicle):
        if type(item.mileage_km) is not int or not 0 <= item.mileage_km <= 2147483647:
            raise CatalogError("Enter a non-negative whole number for mileage.")
        if any(type(i) is not int or i <= 0 for i in (item.branch_id, item.model_id)):
            raise CatalogError("Select a branch and a model.")
        if not isinstance(item.is_active, bool):
            raise CatalogError("Select a valid vehicle status.")
        return replace(item, plate=_identifier(item.plate, "license plate"))
    if isinstance(item, Customer):
        email = (item.email or "").strip()
        if email and not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", email):
            raise CatalogError("Enter a valid email address or leave it blank.")
        if type(item.license_expires_on) is not date:
            raise CatalogError("Enter a valid driving license expiry date.")
        return replace(
            item,
            full_name=_required(item.full_name, "customer name"),
            phone=_phone(item.phone),
            email=email or None,
            license_number=_identifier(item.license_number, "license number"),
        )
    raise CatalogError("Unsupported record.")


def _check_current(conn: Connection, previous: Record) -> None:
    if previous.id is None or repo.lock(conn, previous) != previous:
        raise CatalogError("This record changed or was removed. Refresh and try again.")


def _check_edit(conn: Connection, old: Record, new: Record) -> None:
    if isinstance(old, Vehicle) and isinstance(new, Vehicle):
        if new.mileage_km < old.mileage_km:
            raise CatalogError("Mileage cannot decrease.")
        # The vehicle lock is held. Check commitments in a fresh statement.
        usage = repo.usage(conn, old.id)
        if usage.history and old.model_id != new.model_id:
            raise CatalogError("A vehicle with history must keep its original model.")
        if usage.rented and old.mileage_km != new.mileage_km:
            raise CatalogError("Mileage cannot change during an open rental.")
        if old.branch_id != new.branch_id or (old.is_active and not new.is_active):
            if usage.confirmed or usage.rented or usage.maintenance:
                raise CatalogError(
                    "Resolve open reservations, rentals or maintenance before moving "
                    "or deactivating this vehicle."
                )
    if isinstance(old, Model) and isinstance(new, Model):
        if (old.make, old.model_name, old.model_year) != (new.make, new.model_name, new.model_year):
            if repo.used_model(conn, old.id):
                raise CatalogError("This model has history. Only its daily rate can change.")


class Catalog:
    def __init__(self, accounts: Accounts) -> None:
        self.accounts = accounts

    def records[T: Record](self, kind: type[T], query: str = "") -> list[T]:
        with self.accounts.operation() as conn:
            return repo.records(conn, kind, query)

    def fleet(self) -> tuple[list[Branch], list[Model], list[Vehicle]]:
        with self.accounts.operation(snapshot=True) as conn:
            return (
                repo.records(conn, Branch),
                repo.records(conn, Model),
                repo.records(conn, Vehicle),
            )

    def save[T: Record](self, item: T, previous: T | None = None) -> T:
        with self.accounts.operation() as conn:
            clean = _validate(item)
            if previous is None:
                if clean.id is not None:
                    raise CatalogError("Refresh before editing an existing record.")
            else:
                if type(previous) is not type(clean) or previous.id != clean.id:
                    raise CatalogError("Record identity cannot change.")
                # Model identity edits lock their vehicles before the model, as pickup does.
                if isinstance(previous, Model):
                    _check_edit(conn, previous, clean)
                _check_current(conn, previous)
                if isinstance(previous, Vehicle):
                    _check_edit(conn, previous, clean)
            return replace(clean, id=repo.save(conn, clean))

    def delete(self, previous: Record) -> None:
        with self.accounts.operation() as conn:
            if isinstance(previous, Extra):
                raise CatalogError("Deactivate extra services instead of deleting them.")
            _check_current(conn, previous)
            if isinstance(previous, Vehicle) and repo.usage(conn, previous.id).history:
                raise CatalogError("This vehicle has history. Use Edit to deactivate it instead.")
            # Database foreign keys also guard against references added after the list was read.
            repo.delete(conn, previous)

    def history(self, customer_id: int) -> list[History]:
        with self.accounts.operation() as conn:
            return repo.history(conn, customer_id)
