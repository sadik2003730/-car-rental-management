"""Operational reporting for signed-in Staff and Admins."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.repositories import reports as repo
from app.repositories.reports import Dashboard
from app.services.accounts import Accounts

REPORTS = {
    "Monthly revenue": ("Payment", ["Month", "Revenue (TRY)"]),
    "Popular car models": ("Pickup", ["Make", "Model", "Year", "Pickups"]),
    "Overdue rentals": ("Due", ["Rental", "Branch", "Plate", "Customer", "Due in Istanbul"]),
    "Outstanding balances": (
        "Return",
        ["Rental", "Branch", "Customer", "Total", "Paid", "Due (TRY)"],
    ),
    "Branch activity": ("Pickup", ["Month", "Code", "Branch", "Pickups"]),
}


class ReportError(Exception):
    """Invalid report selection."""


@dataclass(frozen=True)
class Report:
    rows: list[tuple]
    total: Decimal | int
    unit: str


class Reports:
    def __init__(self, accounts: Accounts) -> None:
        self.accounts = accounts

    def dashboard(self) -> tuple[Dashboard, list[tuple]]:
        with self.accounts.operation(snapshot=True) as conn:
            return repo.dashboard(conn), repo.upcoming(conn)

    def run(
        self,
        name: str,
        branch_id: int | None = None,
        first: date | None = None,
        last: date | None = None,
    ) -> Report:
        with self.accounts.operation() as conn:
            if name not in REPORTS:
                raise ReportError("Select a report.")
            start = first.replace(day=1) if first else None
            end = None
            if last:
                try:
                    end = (last.replace(day=1) + timedelta(days=31)).replace(day=1)
                except OverflowError:
                    raise ReportError("Choose an earlier end month.") from None
            if start and end and start >= end:
                raise ReportError("The first month must be on or before the last month.")
            rows = repo.report(conn, name, branch_id, start, end)
            if name == "Overdue rentals":
                return Report(rows, len(rows), "overdue")
            currency = name in ("Monthly revenue", "Outstanding balances")
            total = sum((row[-1] for row in rows), Decimal("0.00") if currency else 0)
            return Report(rows, total, "TRY" if currency else "pickups")
