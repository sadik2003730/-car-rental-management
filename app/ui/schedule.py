"""Shared scheduling forms and the reservations and maintenance lists."""

from datetime import datetime

from PyQt6.QtCore import QDateTime, QLocale, Qt, QTimeZone, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from app.db.connection import DatabaseError
from app.services.accounts import AccessDenied, Accounts
from app.services.catalog import Branch, Catalog, Customer, Model, Vehicle
from app.services.rentals import RentalError, Rentals
from app.services.schedule import ISTANBUL, Maintenance, Reservation, Schedule, ScheduleError
from app.ui.catalog import booking_status, grid, model_name, populate
from app.ui.rentals import Pickup
from app.ui.theme import button, label, stamp


def date_field(value: QDateTime) -> QDateTimeEdit:
    edit = QDateTimeEdit()
    edit.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))
    edit.setTimeZone(value.timeZone())
    edit.setDateTime(value)
    edit.setCalendarPopup(True)
    edit.setDisplayFormat("dd MMM yyyy   HH:mm")
    return edit


class Allocation(QDialog):
    def __init__(self, page: SchedulePage) -> None:
        super().__init__(page)
        self.service = page.service
        self.maintenance = page.maintenance
        self.saved: int | None = None
        title = "Schedule maintenance" if self.maintenance else "New reservation"
        self.setWindowTitle(title)
        self.setFixedWidth(540)
        box = QVBoxLayout(self)
        box.setContentsMargins(26, 24, 26, 24)
        box.setSpacing(10)
        box.addWidget(label(title, "heading"))
        box.addWidget(
            label("All times are local to Istanbul. Use the calendar or type a date.", "muted")
        )
        form = QFormLayout()
        form.setSpacing(10)
        box.addLayout(form)
        self.branch = QComboBox()
        self.model = QComboBox()
        self.model.addItem("All models")
        self.vehicle = QComboBox()
        self.vehicle.setPlaceholderText("Find available vehicles first")
        for branch in page.catalog.records(Branch):
            self.branch.addItem(f"{branch.code} · {branch.name}", branch.id)
        for model in page.catalog.records(Model):
            self.model.addItem(model_name(model), model.id)
        form.addRow("Branch", self.branch)
        form.addRow("Model", self.model)
        now = QDateTime.currentDateTimeUtc().toTimeZone(QTimeZone(b"Europe/Istanbul"))
        start = QDateTime.fromSecsSinceEpoch(
            (now.toSecsSinceEpoch() // 3600 + 1) * 3600, now.timeZone()
        )
        self.start = date_field(start)
        self.end = date_field(start.addSecs(3600) if self.maintenance else start.addDays(1))
        form.addRow("Start", self.start)
        form.addRow("End", self.end)
        self.find = button("Find available vehicles", "secondary")
        self.find.setDefault(True)
        self.find.clicked.connect(self.lookup)
        form.addRow("", self.find)
        form.addRow("Vehicle", self.vehicle)
        if self.maintenance:
            self.description = QLineEdit()
            self.description.setPlaceholderText("Work to be performed")
            form.addRow("Description", self.description)
        else:
            self.customer = QComboBox()
            self.customer.setPlaceholderText("Select a customer")
            for person in page.catalog.records(Customer):
                self.customer.addItem(f"{person.full_name} · #{person.id}", person.id)
            self.customer.setCurrentIndex(-1)
            form.addRow("Customer", self.customer)
        self.message = label("", "muted")
        self.error = label("", "error")
        for field in (self.message, self.error):
            field.setWordWrap(True)
            box.addWidget(field)
        actions = QHBoxLayout()
        cancel = button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        self.save = button("Schedule" if self.maintenance else "Reserve")
        self.save.clicked.connect(self.submit)
        self.save.setAutoDefault(False)
        actions.addWidget(cancel)
        actions.addWidget(self.save)
        box.addLayout(actions)
        for combo in (self.branch, self.model):
            combo.currentIndexChanged.connect(self.reset)
        for edit in (self.start, self.end):
            edit.dateTimeChanged.connect(self.reset)
        self.vehicle.currentIndexChanged.connect(self.select)
        self.reset()

    def select(self) -> None:
        selected = self.vehicle.currentData() is not None
        self.save.setEnabled(selected)
        self.find.setDefault(not selected)
        self.save.setDefault(selected)
        if selected:
            self.message.setText("Availability will be checked again when you save.")

    def reset(self) -> None:
        self.vehicle.clear()
        self.vehicle.setPlaceholderText("Find available vehicles first")
        self.select()
        self.message.clear()
        self.error.clear()
        if not self.branch.count():
            self.error.setText("Add a branch and vehicles in Fleet first.")
        elif not self.maintenance and not self.customer.count():
            self.error.setText("Add a customer in Customers before reserving a vehicle.")

    def interval(self) -> tuple[datetime, datetime]:
        # Windows epoch conversion cannot represent the calendar's entire range.
        def local_time(edit: QDateTimeEdit) -> datetime:
            return datetime.combine(edit.date().toPyDate(), edit.time().toPyTime(), ISTANBUL)

        return local_time(self.start), local_time(self.end)

    def lookup(self) -> None:
        self.reset()
        try:
            cars = self.service.available(
                self.branch.currentData(), *self.interval(), self.model.currentData()
            )
        except AccessDenied:
            self.reject()
            return
        except (DatabaseError, ScheduleError) as exc:
            self.error.setText(str(exc))
            return
        for car in cars:
            text = f"{car.plate} · {car.model}"
            if not self.maintenance:
                text += f" · {car.daily_rate:,.2f} TRY/day"
            self.vehicle.addItem(text, car.id)
        self.vehicle.setPlaceholderText("Select an available vehicle" if cars else "No matches")
        self.vehicle.setCurrentIndex(-1)
        self.message.setText(
            f"{len(cars)} available. Choose a vehicle above."
            if cars
            else "No vehicles available. Try another time, branch or model."
        )

    def submit(self) -> None:
        car_id = self.vehicle.currentData()
        try:
            if self.maintenance:
                self.saved = self.service.schedule(
                    car_id,
                    *self.interval(),
                    self.description.text(),
                    branch_id=self.branch.currentData(),
                    model_id=self.model.currentData(),
                )
            else:
                self.saved = self.service.reserve(
                    self.branch.currentData(),
                    car_id,
                    self.customer.currentData(),
                    *self.interval(),
                    model_id=self.model.currentData(),
                )
        except AccessDenied:
            self.reject()
            return
        except (DatabaseError, ScheduleError) as exc:
            self.error.setText(str(exc))
            return
        self.accept()


def reservation_order(row: Reservation) -> tuple[int, float]:
    if row.status != "confirmed":
        return 3, -row.starts_at.timestamp()
    if row.review_required or row.delayed:
        return 1, row.starts_at.timestamp()
    return (0 if row.in_window else 2), row.starts_at.timestamp()


class SchedulePage(QWidget):
    signed_out = pyqtSignal(str)

    def __init__(self, accounts: Accounts, *, maintenance: bool) -> None:
        super().__init__()
        self.service = Schedule(accounts)
        self.catalog = Catalog(accounts)
        self.maintenance = maintenance
        self.rows: list[Reservation | Maintenance] = []
        self.visible: list[Reservation | Maintenance] = []
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(label("Maintenance" if maintenance else "Reservations", "heading"))
        top.addStretch()
        self.add = button("+   Schedule maintenance" if maintenance else "+   New reservation")
        self.add.clicked.connect(self.create)
        top.addWidget(self.add)
        box.addLayout(top)
        hint = (
            "Choose a plate to see its maintenance history."
            if maintenance
            else "Refresh to check pickup windows. After delays, reconfirm or rebook."
        )
        subtitle = label(hint + "   ·   Istanbul time", "muted")
        subtitle.setWordWrap(True)
        box.addWidget(subtitle)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "Search plate, work or notes…" if maintenance else "Search ID, customer or plate…"
        )
        self.search.setClearButtonEnabled(True)
        self.filter = QComboBox()
        self.scope = QComboBox()
        self.scope.setMaximumWidth(160)
        self.refresh = button("Refresh", "secondary")
        self.refresh.clicked.connect(self.load)
        tools.addWidget(self.search, 1)
        for field in (self.filter, self.scope, self.refresh):
            tools.addWidget(field)
        box.addLayout(tools)
        if maintenance:
            self.filter.addItems(
                ["All statuses", "Scheduled", "In progress", "Overdue", "Completed"]
            )
            columns = ["ID", "Plate", "Description", "Start", "End", "Status"]
        else:
            self.filter.addItems(
                [
                    "All statuses",
                    "Pickup window",
                    "Confirmed",
                    "Review required",
                    "Delay ongoing",
                    "Cancelled",
                    "Converted",
                ]
            )
            columns = ["ID", "Customer", "Plate", "Branch", "Start", "End", "Status"]
        frame = QFrame()
        frame.setObjectName("card")
        card = QVBoxLayout(frame)
        self.table = grid(columns, 2 if maintenance else 1)
        self.table.horizontalHeader().setMinimumSectionSize(48)
        self.table.itemSelectionChanged.connect(self.selection)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.addWidget(self.table, 1)
        card.addWidget(self.empty, 1)
        self.detail = label("", "muted")
        self.detail.setWordWrap(True)
        card.addWidget(self.detail)
        actions = QHBoxLayout()
        self.count = label("", "muted")
        actions.addWidget(self.count)
        actions.addStretch()
        if not maintenance:
            self.cancel = button("Cancel reservation", "danger")
            self.cancel.clicked.connect(self.cancel_booking)
            actions.addWidget(self.cancel)
        self.change = button("Mark complete" if maintenance else "Reconfirm", "secondary")
        self.change.clicked.connect(self.resolve)
        actions.addWidget(self.change)
        if not maintenance:
            self.pickup = button("Pick up")
            self.pickup.clicked.connect(self.open_pickup)
            actions.addWidget(self.pickup)
        card.addLayout(actions)
        box.addWidget(frame, 1)
        self.notice = label("", "muted")
        self.notice.setWordWrap(True)
        box.addWidget(self.notice)
        self.search.textChanged.connect(self.filter_rows)
        self.filter.currentIndexChanged.connect(self.filter_rows)
        self.scope.currentIndexChanged.connect(self.filter_rows)
        self.load(first=True)

    def load(self, *, first: bool = False, message: str = "") -> None:
        try:
            if self.maintenance:
                self.rows = self.service.maintenance()
                self.rows.sort(key=lambda row: row.status not in ("Overdue", "In progress"))
                choices = [(c.plate, c.id) for c in self.catalog.records(Vehicle)]
            else:
                self.rows = self.service.reservations()
                # Prioritize handovers and reviews without changing customer history order.
                self.rows.sort(key=reservation_order)
                choices = [(b.code, b.id) for b in self.catalog.records(Branch)]
        except AccessDenied as exc:
            if first:
                raise
            self.signed_out.emit(str(exc))
            return
        except DatabaseError as exc:
            self.rows = []
            self.filter_rows()
            self.notice.setText(str(exc))
            return
        selected = self.scope.currentData()
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem("All vehicles" if self.maintenance else "All branches")
        for name, key in choices:
            self.scope.addItem(name, key)
        self.scope.setCurrentIndex(max(0, self.scope.findData(selected)))
        self.scope.blockSignals(False)
        self.filter_rows()
        self.notice.setText(message)

    def filter_rows(self) -> None:
        self.visible = []
        data = []
        query = self.search.text().strip().casefold()
        for row in self.rows:
            times = [stamp(row.starts_at), stamp(row.ends_at)]
            if isinstance(row, Reservation):
                key = row.branch_id
                values = [
                    str(row.id),
                    row.customer,
                    row.plate,
                    row.branch_code,
                    *times,
                    booking_status(row),
                ]
                extra = row.branch
            else:
                key = row.car_id
                values = [str(row.id), row.plate, row.description, *times, row.status]
                extra = row.completion_notes or ""
            if self.scope.currentData() is not None and self.scope.currentData() != key:
                continue
            status = self.filter.currentText()
            if status == "Pickup window":
                if (
                    not isinstance(row, Reservation)
                    or not row.in_window
                    or values[-1] != "Confirmed"
                ):
                    continue
            elif self.filter.currentIndex() > 0 and status != values[-1]:
                continue
            if query in " ".join([*values, extra]).casefold():
                data.append(values)
                self.visible.append(row)
        populate(self.table, data)
        self.table.setVisible(bool(data))
        self.empty.setVisible(not data)
        self.empty.setText(
            "No matches. Try another filter."
            if self.rows
            else "No maintenance history yet. Schedule maintenance to add the first job."
            if self.maintenance
            else "No reservations yet. Choose New reservation to find an available vehicle."
        )
        self.count.setText(f"{len(data)} of {len(self.rows)}")
        self.table.clearSelection()
        self.selection()

    def selected(self) -> Reservation | Maintenance | None:
        index = self.table.currentRow()
        if self.table.selectedItems() and 0 <= index < len(self.visible):
            return self.visible[index]
        return None

    def selection(self) -> None:
        row = self.selected()
        self.detail.clear()
        if self.maintenance:
            self.change.setEnabled(
                isinstance(row, Maintenance) and row.status in ("In progress", "Overdue")
            )
            if isinstance(row, Maintenance):
                text = row.description
                if row.completed_at:
                    text += f"   ·   Completed {stamp(row.completed_at)}"
                    if row.completion_notes:
                        text += "   ·   " + row.completion_notes
                self.detail.setText(text)
        else:
            self.cancel.setEnabled(isinstance(row, Reservation) and row.status == "confirmed")
            self.pickup.setEnabled(
                isinstance(row, Reservation)
                and row.status == "confirmed"
                and row.in_window
                and not row.review_required
                and not row.delayed
            )
            self.change.setEnabled(
                isinstance(row, Reservation) and row.review_required and not row.delayed
            )
            if isinstance(row, Reservation) and row.delayed:
                self.detail.setText("Vehicle overdue. Wait for release or cancel and rebook.")
            elif isinstance(row, Reservation) and row.status == "confirmed":
                if row.review_required:
                    self.detail.setText(
                        "Review this booking before pickup. Reconfirm or cancel and rebook."
                    )
                elif not row.in_window:
                    self.detail.setText("Refresh during the reservation interval to enable pickup.")
        self.detail.setVisible(bool(self.detail.text()))

    def create(self) -> None:
        try:
            dialog = Allocation(self)
        except AccessDenied as exc:
            self.signed_out.emit(str(exc))
            return
        except DatabaseError as exc:
            self.notice.setText(str(exc))
            return
        dialog.exec()
        saved = dialog.saved
        dialog.deleteLater()
        if saved:
            self.search.clear()
            self.filter.setCurrentIndex(0)
            self.scope.setCurrentIndex(0)
        self.load(message=f"Saved record #{saved}." if saved else "")
        for index, row in enumerate(self.visible):
            if row.id == saved:
                self.table.selectRow(index)
                break

    def open_pickup(self) -> None:
        row = self.selected()
        if not isinstance(row, Reservation):
            return
        try:
            dialog = Pickup(self, Rentals(self.service.accounts), row)
        except AccessDenied as exc:
            self.signed_out.emit(str(exc))
            return
        except (DatabaseError, RentalError) as exc:
            self.load(message=str(exc))
            return
        dialog.exec()
        self.load(message=dialog.message)
        dialog.deleteLater()

    def cancel_booking(self) -> None:
        row = self.selected()
        if not isinstance(row, Reservation):
            return
        answer = QMessageBox.question(
            self,
            "Cancel reservation",
            f"Cancel reservation #{row.id} starting {stamp(row.starts_at)}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.service.cancel(row)
            except AccessDenied as exc:
                self.signed_out.emit(str(exc))
                return
            except (DatabaseError, ScheduleError) as exc:
                self.load(message=str(exc))
                return
            self.load(message="Reservation cancelled.")

    def resolve(self) -> None:
        row = self.selected()
        try:
            if isinstance(row, Maintenance):
                notes, ok = QInputDialog.getText(
                    self,
                    "Complete maintenance",
                    f"Complete work #{row.id} now? Add optional notes below.",
                )
                if not ok:
                    return
                count = self.service.complete(row, notes)
                message = "Maintenance completed."
                if count:
                    message += f" Open Reservations to review {count} affected booking(s)."
            elif isinstance(row, Reservation):
                self.service.reconfirm(row)
                message = "Reservation reconfirmed."
            else:
                return
        except AccessDenied as exc:
            self.signed_out.emit(str(exc))
            return
        except (DatabaseError, ScheduleError) as exc:
            message = str(exc)
        self.load(message=message)
