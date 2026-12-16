"""Fleet and customer directory screens."""

from datetime import date

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QResizeEvent
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.db.connection import DatabaseError
from app.services.accounts import AccessDenied
from app.services.catalog import (
    Branch,
    Catalog,
    CatalogError,
    Customer,
    Extra,
    History,
    Model,
    Record,
    Vehicle,
    daily_rate,
    license_expired,
    money,
)
from app.ui.theme import button, label

TITLES = {
    Vehicle: "vehicle",
    Model: "model",
    Branch: "branch",
    Customer: "customer",
    Extra: "service",
}
COLUMNS = {
    Extra: ["Service", "Unit price (TRY)", "Status"],
    Branch: ["Code", "Branch", "Address", "Phone"],
    Model: ["Make", "Model", "Year", "Daily rate (TRY)"],
    Vehicle: ["Plate", "Model", "Branch", "Mileage (km)", "Status"],
    Customer: ["Name", "Phone", "Email", "License", "Expires", "Status"],
}


def model_name(model: Model) -> str:
    return f"{model.make} {model.model_name} · {model.model_year}"


class RecordTable(QTableWidget):
    """Prefer horizontal scrolling to squeezing a name into the last few pixels."""

    def __init__(self, columns: int, stretch: int) -> None:
        super().__init__(0, columns)
        self.stretch = stretch
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setWordWrap(False)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        header = self.horizontalHeader()
        mode = QHeaderView.ResizeMode
        narrow = self.columnCount() >= 5 and self.viewport().width() < 760
        desired = mode.ResizeToContents if narrow else mode.Stretch
        if header.sectionResizeMode(self.stretch) != desired:
            header.setSectionResizeMode(self.stretch, desired)


def grid(columns: list[str], stretch: int = 0) -> QTableWidget:
    table = RecordTable(len(columns), stretch)
    table.setHorizontalHeaderLabels(columns)
    for index, title in enumerate(columns):
        if "TRY" in title or title in (
            "Mileage (km)",
            "Total",
            "Paid",
            "Balance",
            "Pickups",
            "Quantity",
        ):
            table.horizontalHeaderItem(index).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
    table.setShowGrid(False)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(48)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header = table.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setMinimumSectionSize(90)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return table


def populate(table: QTableWidget, rows: list[list[str]]) -> None:
    table.clearContents()
    table.setRowCount(len(rows))
    for i, values in enumerate(rows):
        for j, value in enumerate(values):
            cell = QTableWidgetItem(value)
            cell.setToolTip(value)
            header = table.horizontalHeaderItem(j)
            if header.textAlignment():
                cell.setTextAlignment(Qt.AlignmentFlag(header.textAlignment()))
            if header.text() in ("Status", "Outcome"):
                color = "#087768"
                if value in ("Cancelled", "Inactive", "Converted"):
                    color = "#556a80"
                elif value in ("Overdue", "Expired", "Delay ongoing", "Denied", "Failed"):
                    color = "#ad3147"
                elif value in ("Review required", "Partial", "Unpaid", "Outstanding"):
                    color = "#ad532e"
                cell.setForeground(QColor(color))
            table.setItem(i, j, cell)


class Editor(QDialog):
    def __init__(self, parent: CatalogPage, previous: Record | None) -> None:
        super().__init__(parent)
        self.kind = parent.kind
        self.catalog = parent.catalog
        self.previous = previous
        self.saved: Record | None = None
        title = ("Edit " if previous else "Add ") + TITLES[self.kind]
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        box = QVBoxLayout(self)
        box.setContentsMargins(26, 24, 26, 24)
        box.setSpacing(18)
        box.addWidget(label(title, "heading"))
        form = QFormLayout()
        form.setSpacing(12)
        box.addLayout(form)

        def field(title: str, value: str = "", hint: str = "") -> QLineEdit:
            entry = QLineEdit(value)
            entry.setPlaceholderText(hint)
            entry.setAccessibleName(title)
            form.addRow(title, entry)
            return entry

        if self.kind is Extra:
            extra = previous if isinstance(previous, Extra) else None
            self.name = field("Service", extra.name if extra else "")
            self.price = field("Unit price (TRY)", str(extra.unit_price) if extra else "", "0.00")
            self.active = QCheckBox("Available at pickup")
            self.active.setChecked(extra.is_active if extra else True)
            form.addRow("", self.active)
        elif self.kind is Branch:
            b = previous if isinstance(previous, Branch) else None
            self.code = field("Branch code", b.code if b else "")
            self.name = field("Branch name", b.name if b else "")
            self.address = field("Address", b.address if b else "")
            self.phone = field("Phone", b.phone if b and b.phone else "", "Optional")
        elif self.kind is Model:
            m = previous if isinstance(previous, Model) else None
            self.make = field("Make", m.make if m else "")
            self.name = field("Model", m.model_name if m else "")
            self.year = field("Model year", str(m.model_year) if m else "", "YYYY")
            self.rate = field("Daily rate (TRY)", str(m.daily_rate) if m else "", "0.00")
        elif self.kind is Vehicle:
            v = previous if isinstance(previous, Vehicle) else None
            self.plate = field("License plate", v.plate if v else "")
            self.branch = QComboBox()
            self.model = QComboBox()
            for branch in parent.branches.values():
                self.branch.addItem(f"{branch.code} · {branch.name}", branch.id)
            for model in parent.models.values():
                self.model.addItem(model_name(model), model.id)
            for title, combo in (("Branch", self.branch), ("Model", self.model)):
                combo.setAccessibleName(title)
                combo.setMaximumWidth(300)
                form.addRow(title, combo)
            if v:
                self.branch.setCurrentIndex(self.branch.findData(v.branch_id))
                self.model.setCurrentIndex(self.model.findData(v.model_id))
            self.mileage = field("Mileage (km)", str(v.mileage_km) if v else "0")
            self.active = QCheckBox("Vehicle active")
            self.active.setChecked(v.is_active if v else True)
            form.addRow("", self.active)
        else:
            c = previous if isinstance(previous, Customer) else None
            self.name = field("Full name", c.full_name if c else "")
            self.phone = field("Phone", c.phone if c else "")
            self.email = field("Email", c.email if c and c.email else "", "Optional")
            self.license = field("License number", c.license_number if c else "")
            self.expiry = field(
                "License expiry", str(c.license_expires_on) if c else "", "YYYY-MM-DD"
            )

        self.error = label("", "error")
        self.error.setWordWrap(True)
        box.addWidget(self.error)
        actions = QHBoxLayout()
        cancel = button("Cancel", "secondary")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.save = button("Save changes" if previous else "Save")
        self.save.setDefault(True)
        self.save.clicked.connect(self.submit)
        actions.addWidget(self.save)
        box.addLayout(actions)

    def values(self) -> Record:
        key = self.previous.id if self.previous else None
        if self.kind is Extra:
            return Extra(
                self.name.text(),
                money(self.price.text(), "unit price", allow_zero=True),
                self.active.isChecked(),
                key,
            )
        if self.kind is Branch:
            return Branch(
                self.code.text(), self.name.text(), self.address.text(), self.phone.text(), key
            )
        if self.kind is Model:
            try:
                year = int(self.year.text())
            except ValueError:
                raise CatalogError("Enter a four-digit year.") from None
            return Model(
                self.make.text(), self.name.text(), year, daily_rate(self.rate.text()), key
            )
        if self.kind is Vehicle:
            try:
                mileage = int(self.mileage.text())
            except ValueError:
                raise CatalogError("Enter mileage in whole kilometers.") from None
            return Vehicle(
                self.plate.text(),
                self.branch.currentData(),
                self.model.currentData(),
                mileage,
                self.active.isChecked(),
                key,
            )
        try:
            entered = self.expiry.text().strip()
            expiry = date.fromisoformat(entered)
            if expiry.isoformat() != entered:
                raise ValueError
        except ValueError:
            raise CatalogError("Enter a real expiry date in YYYY-MM-DD format.") from None
        return Customer(
            self.name.text(), self.phone.text(), self.license.text(), expiry, self.email.text(), key
        )

    def submit(self) -> None:
        try:
            self.saved = self.catalog.save(self.values(), self.previous)
        except (CatalogError, DatabaseError) as exc:
            self.error.setText(str(exc))
            return
        except AccessDenied:
            self.reject()
            return
        self.accept()


def booking_status(row: History) -> str:
    if row.delayed:
        return "Delay ongoing"
    return "Review required" if row.review_required else row.status.title()


class CustomerHistory(QDialog):
    def __init__(self, parent: QWidget, customer: Customer, history: list[History]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Customer history")
        self.resize(930, 500)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(14)
        box.addWidget(label(customer.full_name, "heading"))
        box.addWidget(label("Reservation and rental history · Istanbul time", "muted"))
        tabs = QTabWidget()
        box.addWidget(tabs)
        bookings = [
            [
                str(h.reservation_id),
                h.plate,
                h.branch,
                h.starts_at.strftime("%d %b %Y %H:%M"),
                h.ends_at.strftime("%d %b %Y %H:%M"),
                booking_status(h),
            ]
            for h in history
        ]
        rentals = [
            [
                str(h.rental_id),
                h.plate,
                h.picked_up_at.strftime("%d %b %Y %H:%M"),
                h.due_at.strftime("%d %b %Y %H:%M"),
                h.returned_at.strftime("%d %b %Y %H:%M") if h.returned_at else "Open",
                f"{h.total_charge:,.2f}" if h.total_charge is not None else "—",
            ]
            for h in history
            if h.rental_id is not None
        ]
        for title, columns, rows in (
            ("Reservations", ["ID", "Plate", "Branch", "Start", "End", "Status"], bookings),
            ("Rentals", ["ID", "Plate", "Pickup", "Due", "Return", "Total (TRY)"], rentals),
        ):
            if rows:
                table = grid(columns, 1)
                populate(table, rows)
                tabs.addTab(table, f"{title} ({len(rows)})")
            else:
                empty = label(f"No {title.lower()} recorded for this customer.", "muted")
                empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
                tabs.addTab(empty, f"{title} (0)")
        close = button("Close", "secondary")
        close.clicked.connect(self.accept)
        box.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)


class CatalogPage(QWidget):
    signed_out = pyqtSignal(str)

    def __init__(self, catalog: Catalog, *, customers: bool = False, extras: bool = False) -> None:
        super().__init__()
        self.catalog = catalog
        self.kind = Extra if extras else Customer if customers else Vehicle
        self.branches: dict[int, Branch] = {}
        self.models: dict[int, Model] = {}
        self.rows: list[Record] = []
        self.visible: list[Record] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(
            label("Extras" if extras else "Customers" if customers else "Fleet", "heading")
        )
        top.addStretch()
        self.add = button("")
        self.add.clicked.connect(lambda: self.edit(None))
        top.addWidget(self.add)
        layout.addLayout(top)
        if extras:
            layout.addWidget(
                label("Each unit is charged once. Edit a service to deactivate it.", "muted")
            )
        elif customers:
            layout.addWidget(
                label("Contact details, driving licenses and rental history.", "muted")
            )
        else:
            self.tabs = QTabBar()
            self.tabs.setExpanding(False)
            for name in ("Vehicles", "Models", "Branches"):
                self.tabs.addTab(name)
            self.tabs.currentChanged.connect(self.switch)
            layout.addWidget(self.tabs)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_rows)
        self.filter = QComboBox()
        self.filter.setMaximumWidth(205)
        self.filter.currentIndexChanged.connect(self.filter_rows)
        self.location = QComboBox()
        self.location.setMaximumWidth(175)
        self.location.currentIndexChanged.connect(self.filter_rows)
        refresh = button("Refresh", "secondary")
        refresh.clicked.connect(self.load)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.filter)
        tools.addWidget(self.location)
        tools.addWidget(refresh)
        layout.addLayout(tools)
        frame = QFrame()
        frame.setObjectName("card")
        self.box = QVBoxLayout(frame)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.box.addWidget(self.empty, 1)
        actions = QHBoxLayout()
        self.count = label("", "muted")
        actions.addWidget(self.count)
        actions.addStretch()
        if customers:
            self.history = button("View history", "secondary")
            self.history.clicked.connect(self.show_history)
            actions.addWidget(self.history)
        self.remove = button("Delete", "danger")
        if extras:
            self.remove.hide()
        self.remove.clicked.connect(self.delete)
        self.change = button("Edit", "secondary")
        self.change.clicked.connect(self.edit_selected)
        actions.addWidget(self.remove)
        actions.addWidget(self.change)
        self.box.addLayout(actions)
        layout.addWidget(frame, 1)
        self.notice = label("", "muted")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.switch(0, first_load=True)

    def switch(self, index: int, *, first_load: bool = False) -> None:
        if self.kind not in (Customer, Extra):
            self.kind = (Vehicle, Model, Branch)[index]
        if hasattr(self, "table"):
            self.table.hide()
            self.box.removeWidget(self.table)
            self.table.deleteLater()
        self.table = grid(COLUMNS[self.kind], 1 if self.kind in (Vehicle, Branch) else 0)
        self.table.itemSelectionChanged.connect(self.selection)
        self.table.doubleClicked.connect(self.edit_selected)
        self.box.insertWidget(0, self.table, 1)
        self.add.setText("+   Add " + TITLES[self.kind])
        self.location.setVisible(self.kind is Vehicle)
        self.rows = []
        self.search.clear()
        self.search.setPlaceholderText(
            {
                Vehicle: "Search plate, model or branch…",
                Model: "Search make, model or year…",
                Branch: "Search code, name or address…",
                Customer: "Search name, contact or license…",
                Extra: "Search services…",
            }[self.kind]
        )
        self.load(reset=True, first_load=first_load)

    @staticmethod
    def choices(combo: QComboBox, names: list[str], reset: bool) -> None:
        selected = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(names)
        if not reset and selected in names:
            combo.setCurrentText(selected)
        combo.blockSignals(False)

    def load(self, *, reset: bool = False, first_load: bool = False, message: str = "") -> bool:
        self.notice.clear()
        try:
            if self.kind is Extra:
                self.rows = self.catalog.records(Extra)
                filters = ["All statuses", "Active", "Inactive"]
            elif self.kind is Customer:
                self.rows = self.catalog.records(Customer)
                filters = ["All licenses", "Valid", "Expired"]
            else:
                branches, models, cars = self.catalog.fleet()
                self.branches = {b.id: b for b in branches}
                self.models = {m.id: m for m in models}
                self.rows = {Branch: branches, Model: models, Vehicle: cars}[self.kind]
                filters = {
                    Vehicle: ["All statuses", "Active", "Inactive"],
                    Model: ["All makes", *sorted({m.make for m in models})],
                    Branch: ["All branches", "With phone", "Without phone"],
                }[self.kind]
                self.choices(self.location, ["All branches", *[b.code for b in branches]], reset)
        except AccessDenied as exc:
            if first_load:
                raise
            self.signed_out.emit(str(exc))
            return False
        except DatabaseError as exc:
            self.rows = []
            self.filter_rows()
            self.notice.setText(f"{message} {exc}".strip())
            return False
        self.choices(self.filter, filters, reset)
        self.filter_rows()
        self.notice.setText(message)
        return True

    def display(self, item: Record) -> tuple[list[str], str]:
        if isinstance(item, Extra):
            status = "Active" if item.is_active else "Inactive"
            return [item.name, f"{item.unit_price:,.2f}", status], status
        if isinstance(item, Vehicle):
            model = self.models.get(item.model_id)
            branch = self.branches.get(item.branch_id)
            status = "Active" if item.is_active else "Inactive"
            return [
                item.plate,
                model_name(model) if model else "—",
                f"{branch.code} · {branch.name}" if branch else "—",
                f"{item.mileage_km:,}",
                status,
            ], status
        if isinstance(item, Model):
            return [
                item.make,
                item.model_name,
                str(item.model_year),
                f"{item.daily_rate:,.2f}",
            ], item.make
        if isinstance(item, Branch):
            return [item.code, item.name, item.address, item.phone or "—"], (
                "With phone" if item.phone else "Without phone"
            )
        status = "Expired" if license_expired(item) else "Valid"
        return [
            item.full_name,
            item.phone,
            item.email or "—",
            item.license_number,
            item.license_expires_on.isoformat(),
            status,
        ], status

    def filter_rows(self) -> None:
        query = self.search.text().strip().casefold()
        self.visible = []
        rows = []
        for item in self.rows:
            values, tag = self.display(item)
            if self.filter.currentIndex() > 0 and tag != self.filter.currentText():
                continue
            if isinstance(item, Vehicle) and self.location.currentIndex() > 0:
                branch = self.branches.get(item.branch_id)
                if not branch or branch.code != self.location.currentText():
                    continue
            if query in " ".join(values).casefold():
                self.visible.append(item)
                rows.append(values)
        populate(self.table, rows)
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        text = (
            "No matches. Try another search or filter."
            if self.rows
            else (f"No records yet. Add a {TITLES[self.kind]} to get started.")
        )
        if self.kind is Vehicle and not (self.branches and self.models):
            text = "Create a branch and a model in the tabs above, then add your first vehicle."
        self.empty.setText(text)
        self.count.setText(f"{len(rows)} of {len(self.rows)}")
        self.table.clearSelection()
        self.selection()

    def selection(self) -> None:
        enabled = bool(self.table.selectedItems())
        self.remove.setEnabled(enabled)
        self.change.setEnabled(enabled)
        if self.kind is Customer:
            self.history.setEnabled(enabled)

    def edit_selected(self) -> None:
        if self.table.selectedItems():
            self.edit(self.visible[self.table.currentRow()])

    def edit(self, previous: Record | None) -> None:
        if self.kind is Vehicle and not (self.branches and self.models):
            self.notice.setText("Add a branch and a model before adding a vehicle.")
            return
        dialog = Editor(self, previous)
        dialog.exec()
        saved = dialog.saved
        dialog.deleteLater()
        message = f"{TITLES[self.kind].capitalize()} saved." if saved else ""
        if self.load(message=message) and saved:
            if saved in self.visible:
                self.table.selectRow(self.visible.index(saved))
            else:
                self.notice.setText("Saved. Clear the search or filters to see the record.")

    def delete(self) -> None:
        if not self.table.selectedItems():
            return
        record = self.visible[self.table.currentRow()]
        confirm = QMessageBox(self)
        confirm.setWindowTitle("Confirm deletion")
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        confirm.setText(
            f"Delete this {TITLES[self.kind]}?\n" + " · ".join(self.display(record)[0][:2])
        )
        confirm.setInformativeText("This action cannot be undone.")
        confirm.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
        )
        confirm.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if confirm.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            self.catalog.delete(record)
        except AccessDenied as exc:
            self.signed_out.emit(str(exc))
        except (CatalogError, DatabaseError) as exc:
            QMessageBox.warning(self, "Cannot delete", str(exc))
        else:
            self.load(message="Record deleted.")

    def show_history(self) -> None:
        if not self.table.selectedItems():
            return
        customer = self.visible[self.table.currentRow()]
        try:
            history = self.catalog.history(customer.id)
        except AccessDenied as exc:
            self.signed_out.emit(str(exc))
            return
        except DatabaseError as exc:
            self.notice.setText(str(exc))
            return
        dialog = CustomerHistory(self, customer, history)
        dialog.exec()
        dialog.deleteLater()
