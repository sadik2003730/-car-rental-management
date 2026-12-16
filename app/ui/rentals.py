"""Rental handover, return and payment screens."""

from uuid import uuid4

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.db.connection import DatabaseError
from app.services.accounts import AccessDenied, Accounts
from app.services.catalog import Branch, Catalog
from app.services.rentals import Rental, RentalError, Rentals, charge
from app.services.schedule import Reservation
from app.ui.catalog import grid, populate
from app.ui.theme import button, label, stamp


class ActionDialog(QDialog):
    def __init__(self, parent: QWidget, service: Rentals, title: str, action: str) -> None:
        super().__init__(parent)
        self.service = service
        self.message = ""
        self.setWindowTitle(title)
        self.setMinimumWidth(500)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(14)
        box.addWidget(label(title, "heading"))
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        box.addLayout(self.body)
        self.form = QFormLayout()
        self.form.setSpacing(12)
        box.addLayout(self.form)
        self.error = label("", "error")
        self.error.setWordWrap(True)
        box.addWidget(self.error)
        actions = QHBoxLayout()
        cancel = button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.save = button(action)
        self.save.setDefault(True)
        self.save.clicked.connect(self.submit)
        actions.addWidget(self.save)
        box.addLayout(actions)

    def apply(self) -> str:
        raise NotImplementedError

    def submit(self) -> None:
        try:
            self.message = self.apply()
        except AccessDenied:
            self.reject()
            return
        except (DatabaseError, RentalError) as exc:
            self.error.setText(str(exc))
            return
        self.accept()


def mileage(field: QLineEdit) -> int:
    try:
        return int(field.text())
    except ValueError:
        raise RentalError("Enter mileage in whole kilometers.") from None


class Pickup(ActionDialog):
    def __init__(self, parent: QWidget, service: Rentals, booking: Reservation) -> None:
        super().__init__(parent, service, f"Pick up · Reservation #{booking.id}", "Confirm pickup")
        self.booking = booking
        self.offer = service.offer(booking)
        terms = self.offer.terms
        self.body.addWidget(
            label(f"{terms.plate}   ·   {terms.customer}   ·   {booking.branch_code}", "subheading")
        )
        self.body.addWidget(
            label(f"{terms.daily_rate:,.2f} TRY/day   ·   Due {stamp(booking.ends_at)}", "muted")
        )
        self.quantities: dict[int, QSpinBox] = {}
        if self.offer.extras:
            self.body.addWidget(label("Extras   ·   Leave quantity at zero to skip", "muted"))
            table = grid(["Service", "TRY / unit", "Quantity"])
            table.setMinimumWidth(480)
            table.setFixedHeight(min(244, 52 + 48 * len(self.offer.extras)))
            populate(table, [[e.name, f"{e.unit_price:,.2f}", ""] for e in self.offer.extras])
            for index, extra in enumerate(self.offer.extras):
                field = QSpinBox()
                field.setRange(0, 2147483647)
                field.setAccessibleName(extra.name + " quantity")
                table.setCellWidget(index, 2, field)
                self.quantities[extra.id] = field
            self.body.addWidget(table)
        self.km = QLineEdit(str(terms.mileage_km))
        self.form.addRow("Pickup mileage (km)", self.km)

    def apply(self) -> str:
        quantities = {key: spin.value() for key, spin in self.quantities.items() if spin.value()}
        key = self.service.pickup(self.booking, mileage(self.km), quantities, offer=self.offer)
        return f"Rental #{key} opened. View it in Rentals."


class ReturnVehicle(ActionDialog):
    def __init__(self, parent: QWidget, service: Rentals, row: Rental) -> None:
        super().__init__(parent, service, f"Return · Rental #{row.id}", "Record return")
        self.row = row
        self.body.addWidget(label(f"{row.plate}   ·   {row.customer}", "subheading"))
        self.body.addWidget(
            label(f"Pickup branch {row.branch}   ·   Pickup {row.pickup_km:,} km", "muted")
        )
        self.body.addWidget(label("Charges use the time you confirm the return.", "muted"))
        self.branch = QComboBox()
        self.branch.setPlaceholderText("Select actual return branch")
        for b in Catalog(service.accounts).records(Branch):
            self.branch.addItem(f"{b.code} · {b.name}", b.id)
        self.branch.setCurrentIndex(-1)
        self.km = QLineEdit()
        self.km.setPlaceholderText("Final odometer reading")
        self.form.addRow("Return branch", self.branch)
        self.form.addRow("Return mileage (km)", self.km)

    def apply(self) -> str:
        bill, affected = self.service.return_vehicle(
            self.row, self.branch.currentData(), mileage(self.km)
        )
        text = (
            f"Returned · {bill.days} billed day(s) · Base {bill.base:,.2f} + extras "
            f"{bill.extras:,.2f} = {bill.total:,.2f} TRY."
        )
        if affected:
            text += f" Review {affected} affected booking(s) in Reservations."
        return text


class Payment(ActionDialog):
    def __init__(self, parent: QWidget, service: Rentals, row: Rental) -> None:
        super().__init__(parent, service, f"Payment · Rental #{row.id}", "Record payment")
        self.row = row
        self.request_id = uuid4()
        self.body.addWidget(label(f"{row.plate}   ·   {row.customer}", "subheading"))
        self.body.addWidget(
            label(
                f"Total {row.total_charge:,.2f}   ·   Paid {row.paid:,.2f}"
                f"   ·   Balance {row.balance:,.2f} TRY",
                "muted",
            )
        )
        self.amount = QLineEdit(f"{row.balance:.2f}")
        self.method = QComboBox()
        self.method.addItems(["Cash", "Card", "Bank transfer"])
        self.form.addRow("Amount (TRY)", self.amount)
        self.form.addRow("Method", self.method)
        self.body.addWidget(label("Enter a smaller amount for a partial payment.", "muted"))

    def apply(self) -> str:
        try:
            receipt = self.service.pay(
                self.row.id, self.amount.text(), self.method.currentText(), self.request_id
            )
        except DatabaseError as exc:
            # Retain this exact intent if the connection failed around commit.
            self.amount.setReadOnly(True)
            self.method.setEnabled(False)
            self.save.setText("Retry same payment")
            raise RentalError(f"{exc} Retry here or check history before starting again.") from None
        return f"Receipt #{receipt.id} · {receipt.amount:,.2f} TRY recorded."


class Details(QDialog):
    def __init__(self, parent: QWidget, service: Rentals, row: Rental, *, payments: bool) -> None:
        super().__init__(parent)
        title = "Payment history" if payments else "Rental details"
        self.setWindowTitle(title)
        self.resize(690, 460)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(14)
        box.addWidget(label(f"{title} · #{row.id}", "heading"))
        box.addWidget(label(f"{row.customer}   ·   {row.plate}   ·   Branch {row.branch}", "muted"))
        if payments:
            row, entries = service.statement(row.id)
            columns = ["Receipt", "Paid at", "Method", "Amount (TRY)"]
            data = [[str(e.id), stamp(e.paid_at), e.method, f"{e.amount:,.2f}"] for e in entries]
            detail = (
                f"Total {row.total_charge:,.2f}   ·   Paid {row.paid:,.2f}"
                f"   ·   Balance {row.balance:,.2f} TRY"
            )
        else:
            lines = service.lines(row.id)
            columns = ["Extra", "Quantity", "Unit (TRY)", "Line (TRY)"]
            data = [
                [
                    e.name,
                    str(e.quantity),
                    f"{e.unit_price:,.2f}",
                    f"{e.quantity * e.unit_price:,.2f}",
                ]
                for e in lines
            ]
            box.addWidget(
                label(
                    f"Pickup {stamp(row.picked_up_at)} · {row.pickup_km:,} km"
                    f"   /   Due {stamp(row.due_at)}"
                )
            )
            detail = f"Agreed daily rate · {row.daily_rate:,.2f} TRY"
            if row.returned_at:
                bill = charge(row, row.returned_at, lines)
                box.addWidget(label(f"Returned {stamp(row.returned_at)} · {row.return_km:,} km"))
                detail = (
                    f"{bill.days} × {row.daily_rate:,.2f} + {bill.extras:,.2f} extras"
                    f" = {row.total_charge:,.2f} TRY"
                )
        if data:
            self.table = grid(columns, 1 if payments else 0)
            populate(self.table, data)
            box.addWidget(self.table, 1)
        else:
            box.addWidget(
                label("No payments yet." if payments else "No extras selected.", "muted"), 1
            )
        box.addWidget(label(detail, "subheading"))
        if not payments:
            self.service = service
            self.row = row
            box.addWidget(label("Internal notes", "muted"))
            self.notes = QPlainTextEdit(row.internal_notes or "")
            self.notes.setMaximumHeight(78)
            self.notes.setReadOnly(row.returned_at is not None)
            self.notes.setPlaceholderText("No notes" if row.returned_at else "For staff use only")
            box.addWidget(self.notes)
        self.error = label("", "error")
        box.addWidget(self.error)
        actions = QHBoxLayout()
        actions.addStretch()
        close = button("Close", "secondary")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        if not payments and not row.returned_at:
            self.save = button("Save notes")
            self.save.clicked.connect(self.save_notes)
            actions.addWidget(self.save)
        box.addLayout(actions)

    def save_notes(self) -> None:
        try:
            self.service.save_notes(self.row, self.notes.toPlainText())
        except AccessDenied:
            self.reject()
            return
        except (DatabaseError, RentalError) as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class RentalsPage(QWidget):
    signed_out = pyqtSignal(str)
    reservations_requested = pyqtSignal()

    def __init__(self, accounts: Accounts, *, payments: bool) -> None:
        super().__init__()
        self.service = Rentals(accounts)
        self.payments = payments
        self.rows: list[Rental] = []
        self.visible: list[Rental] = []
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(label("Payments" if payments else "Rentals", "heading"))
        top.addStretch()
        if not payments:
            self.go = button("Pick up from Reservations")
            self.go.clicked.connect(lambda: self.reservations_requested.emit())
            top.addWidget(self.go)
        box.addLayout(top)
        box.addWidget(
            label(
                "Returned rentals · All amounts in TRY"
                if payments
                else "Pickup, due dates and returns · Istanbul time",
                "muted",
            )
        )
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search rental ID, customer or plate…")
        tools.addWidget(self.search, 1)
        self.filter = QComboBox()
        self.filter.addItems(
            ["All balances", "Unpaid", "Partial", "Paid"]
            if payments
            else ["All statuses", "Open", "Overdue", "Returned"]
        )
        tools.addWidget(self.filter)
        self.refresh = button("Refresh", "secondary")
        self.refresh.clicked.connect(self.load)
        tools.addWidget(self.refresh)
        box.addLayout(tools)
        frame = QFrame()
        frame.setObjectName("card")
        card = QVBoxLayout(frame)
        columns = ["Total", "Paid", "Balance"] if payments else ["Pickup", "Due"]
        self.table = grid(["Rental", "Customer", "Plate", *columns, "Status"], 1)
        self.table.horizontalHeader().setMinimumSectionSize(60)
        self.table.itemSelectionChanged.connect(self.selection)
        self.table.doubleClicked.connect(self.details)
        card.addWidget(self.table, 1)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.addWidget(self.empty, 1)
        actions = QHBoxLayout()
        self.count = label("", "muted")
        actions.addWidget(self.count)
        actions.addStretch()
        self.view = button("Payment history" if payments else "Rental details", "secondary")
        self.view.clicked.connect(self.details)
        self.action = button("Record payment" if payments else "Return vehicle")
        self.action.clicked.connect(self.edit)
        actions.addWidget(self.view)
        actions.addWidget(self.action)
        card.addLayout(actions)
        box.addWidget(frame, 1)
        self.notice = label("", "muted")
        self.notice.setWordWrap(True)
        box.addWidget(self.notice)
        self.search.textChanged.connect(self.filter_rows)
        self.filter.currentIndexChanged.connect(self.filter_rows)
        self.load(first=True)

    def load(self, *, first: bool = False, message: str = "") -> None:
        try:
            self.rows = [
                row for row in self.service.rentals() if not self.payments or row.returned_at
            ]
        except AccessDenied as exc:
            if first:
                raise
            self.signed_out.emit(str(exc))
            return
        except DatabaseError as exc:
            self.rows = []
            message = str(exc)
        self.filter_rows()
        self.notice.setText(message)

    def filter_rows(self) -> None:
        query = self.search.text().strip().casefold()
        self.visible = []
        data = []
        for row in self.rows:
            if self.payments:
                status = "Paid" if not row.balance else "Partial" if row.paid else "Unpaid"
                fields = [f"{row.total_charge:,.2f}", f"{row.paid:,.2f}", f"{row.balance:,.2f}"]
            else:
                status = "Returned" if row.returned_at else "Overdue" if row.overdue else "Open"
                fields = [stamp(row.picked_up_at), stamp(row.due_at)]
            values = [str(row.id), row.customer, row.plate, *fields, status]
            if self.filter.currentIndex() > 0 and status != self.filter.currentText():
                continue
            if query in " ".join(values).casefold():
                self.visible.append(row)
                data.append(values)
        populate(self.table, data)
        self.table.clearSelection()
        self.table.setVisible(bool(data))
        self.empty.setVisible(not data)
        self.empty.setText(
            "No matches. Try another filter."
            if self.rows
            else "No returned rentals yet."
            if self.payments
            else "Select a confirmed reservation in Reservations to start a rental."
        )
        self.count.setText(f"{len(data)} of {len(self.rows)}")
        self.selection()

    def selected(self) -> Rental | None:
        i = self.table.currentRow()
        return (
            self.visible[i] if self.table.selectedItems() and 0 <= i < len(self.visible) else None
        )

    def selection(self) -> None:
        row = self.selected()
        self.view.setEnabled(bool(row))
        self.action.setEnabled(
            bool(row and (row.balance if self.payments else not row.returned_at))
        )

    def details(self) -> None:
        row = self.selected()
        if row:
            try:
                if not self.payments:
                    row = self.service.current(row.id)
                dialog = Details(self, self.service, row, payments=self.payments)
                saved = dialog.exec()
                self.load(message="Internal notes saved." if saved else "")
                dialog.deleteLater()
            except AccessDenied as exc:
                self.signed_out.emit(str(exc))
            except (DatabaseError, RentalError) as exc:
                self.notice.setText(str(exc))

    def edit(self) -> None:
        row = self.selected()
        if row:
            try:
                current = self.service.current(row.id)
                if current != row:
                    self.load(message="Rental details changed. Review the refreshed list.")
                    return
                dialog = (Payment if self.payments else ReturnVehicle)(self, self.service, row)
            except AccessDenied as exc:
                self.signed_out.emit(str(exc))
                return
            except (DatabaseError, RentalError) as exc:
                self.notice.setText(str(exc))
                return
            dialog.exec()
            self.load(message=dialog.message)
            dialog.deleteLater()
