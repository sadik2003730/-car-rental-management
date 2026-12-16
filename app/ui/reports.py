"""Dashboard and reports using Route tables and native Qt controls."""

from datetime import date, datetime
from decimal import Decimal

from PyQt6.QtCore import QDate, QLocale, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from app.db.connection import DatabaseError
from app.services.accounts import AccessDenied, Accounts
from app.services.catalog import Branch, Catalog
from app.services.reports import REPORTS, ReportError, Reports
from app.services.schedule import ISTANBUL
from app.ui.catalog import grid, populate
from app.ui.theme import button, label, stamp


def display(value: object) -> str:
    if isinstance(value, datetime):
        return stamp(value)
    if isinstance(value, date):
        return value.strftime("%b %Y")
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    return str(value)


class DashboardPage(QWidget):
    navigate = pyqtSignal(str)

    def __init__(self, accounts: Accounts) -> None:
        super().__init__()
        stats, upcoming = Reports(accounts).dashboard()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        header = QHBoxLayout()
        header.addWidget(label("Dashboard", "heading"))
        header.addStretch()
        header.addWidget(label(stamp(stats.as_of) + "  ·  Istanbul", "muted"))
        self.refresh = button("Refresh", "secondary")
        self.refresh.clicked.connect(lambda: self.navigate.emit("Dashboard"))
        header.addWidget(self.refresh)
        box.addLayout(header)
        cards = QGridLayout()
        cards.setSpacing(10)
        self.values = {}
        for i, (title, number) in enumerate(
            [
                ("Fleet total", stats.vehicles),
                ("Available now", stats.available),
                ("Active rentals", stats.active),
                ("In maintenance", stats.maintenance),
                ("Upcoming bookings", stats.upcoming),
                ("Overdue rentals", stats.overdue),
                ("Outstanding · TRY", stats.outstanding),
                (stats.as_of.strftime("%b revenue · TRY"), stats.revenue),
            ]
        ):
            card = QFrame()
            card.setObjectName("card")
            inner = QVBoxLayout(card)
            inner.setContentsMargins(12, 14, 12, 14)
            caption = label(title, "muted")
            caption.setWordWrap(True)
            inner.addWidget(caption)
            value = label(display(number), "subheading")
            value.setToolTip(value.text())
            value.setStyleSheet(
                "color: #ad532e" if title == "Overdue rentals" and number else "color: #086a66"
            )
            self.values[title] = value
            inner.addWidget(value)
            cards.addWidget(card, i // 4, i % 4)
            cards.setColumnStretch(i % 4, 1)
        box.addLayout(cards)
        card = QFrame()
        card.setObjectName("card")
        content = QVBoxLayout(card)
        content.setContentsMargins(16, 14, 16, 14)
        content.addWidget(label("Next reservations", "subheading"))
        self.table = grid(["Start", "Branch", "Plate", "Customer"], 3)
        populate(self.table, [[display(v) for v in row] for row in upcoming])
        self.table.setVisible(bool(upcoming))
        content.addWidget(self.table, 1)
        if not upcoming:
            empty = label("No upcoming reservations.", "muted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            content.addWidget(empty, 1)
        box.addWidget(card, 1)
        links = QHBoxLayout()
        links.addStretch()
        for name in ("Rentals", "Reservations", "Reports"):
            link = button("Open " + name, "" if name == "Reports" else "secondary")
            link.clicked.connect(lambda _, dest=name: self.navigate.emit(dest))
            links.addWidget(link)
        box.addLayout(links)


class ReportsPage(QWidget):
    signed_out = pyqtSignal(str)

    def __init__(self, accounts: Accounts) -> None:
        super().__init__()
        self.service = Reports(accounts)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        heading = QHBoxLayout()
        heading.addWidget(label("Reports", "heading"))
        heading.addStretch()
        self.refresh = button("Refresh", "secondary")
        self.refresh.clicked.connect(self.refresh_reports)
        heading.addWidget(self.refresh)
        box.addLayout(heading)
        filters = QHBoxLayout()
        self.report = QComboBox()
        self.report.addItems(list(REPORTS))
        self.branch = QComboBox()
        self.catalog = Catalog(accounts)
        self.load_branches()
        filters.addWidget(self.report, 1)
        filters.addWidget(self.branch, 1)
        box.addLayout(filters)
        period = QHBoxLayout()
        self.range = QCheckBox("Filter by month")
        period.addWidget(self.range)
        self.start = QDateEdit()
        self.end = QDateEdit()
        today = QDate(datetime.now(ISTANBUL).date())
        for name, field, value in [
            ("From", self.start, today.addMonths(-5)),
            ("Through", self.end, today),
        ]:
            field.setLocale(QLocale(QLocale.Language.English))
            field.setDisplayFormat("MMM yyyy")
            field.setDate(QDate(value.year(), value.month(), 1))
            field.setCalendarPopup(True)
            field.setEnabled(False)
            field.setKeyboardTracking(False)
            field.setAccessibleName(name)
            period.addWidget(label(name, "muted"))
            period.addWidget(field)
            self.range.toggled.connect(field.setEnabled)
            field.dateChanged.connect(self.load)
        period.addStretch()
        box.addLayout(period)
        self.hint = label("", "muted")
        self.hint.setWordWrap(True)
        box.addWidget(self.hint)
        frame = QFrame()
        frame.setObjectName("card")
        self.content = QVBoxLayout(frame)
        self.content.setContentsMargins(14, 14, 14, 14)
        self.summary = label("", "subheading")
        self.content.addWidget(self.summary)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.content.addWidget(self.empty, 1)
        box.addWidget(frame, 1)
        self.report.currentIndexChanged.connect(self.change)
        self.branch.currentIndexChanged.connect(self.load)
        self.range.toggled.connect(self.load)
        self.change(first=True)

    def load_branches(self) -> None:
        branches = self.catalog.records(Branch)
        selected = self.branch.currentData()
        with QSignalBlocker(self.branch):
            self.branch.clear()
            self.branch.addItem("All pickup branches")
            for branch in branches:
                self.branch.addItem(f"{branch.code} · {branch.name}", branch.id)
            self.branch.setCurrentIndex(max(0, self.branch.findData(selected)))

    def refresh_reports(self) -> None:
        try:
            self.load_branches()
        except AccessDenied as exc:
            self.signed_out.emit(str(exc))
        except DatabaseError as exc:
            self.table.hide()
            self.summary.clear()
            self.empty.setText(str(exc))
            self.empty.show()
        else:
            self.load()

    def change(self, *, first: bool = False) -> None:
        name = self.report.currentText()
        basis, headers = REPORTS[name]
        self.hint.setText(f"{basis} month · Inclusive months in Istanbul · Original pickup branch")
        if hasattr(self, "table"):
            self.content.removeWidget(self.table)
            self.table.hide()
            self.table.deleteLater()
        self.chart = name in ("Monthly revenue", "Popular car models", "Branch activity")
        columns = headers + ["Relative volume"] if self.chart else headers
        self.table = grid(columns, len(columns) - 1 if self.chart else headers.index("Customer"))
        self.table.horizontalHeader().setMinimumSectionSize(65)
        self.content.addWidget(self.table, 1)
        self.load(first=first)

    def load(self, *, first: bool = False) -> None:
        self.table.hide()
        self.empty.show()
        self.summary.clear()
        try:
            result = self.service.run(
                self.report.currentText(),
                self.branch.currentData(),
                self.start.date().toPyDate() if self.range.isChecked() else None,
                self.end.date().toPyDate() if self.range.isChecked() else None,
            )
        except AccessDenied as exc:
            if first:
                raise
            self.signed_out.emit(str(exc))
            return
        except (DatabaseError, ReportError) as exc:
            self.empty.setText(str(exc))
            return
        count = len(result.rows)
        suffix = "rental" if count == 1 else "rentals"
        if result.unit == "overdue":
            self.summary.setText(f"{count} overdue {suffix}")
        else:
            group = {
                "Monthly revenue": "month",
                "Popular car models": "model",
                "Outstanding balances": "rental",
                "Branch activity": "branch-month",
            }[self.report.currentText()]
            self.summary.setText(
                f"{display(result.total)} {result.unit}   ·   {count} {group}"
                + ("" if count == 1 else "s")
            )
        populate(self.table, [[display(v) for v in row] for row in result.rows])
        if self.chart and result.rows:
            peak = max(row[-1] for row in result.rows)
            for i, row in enumerate(result.rows):
                bar = QProgressBar()
                bar.setTextVisible(False)
                bar.setRange(0, 1000)
                bar.setValue(int(row[-1] * 1000 / peak))
                bar.setStyleSheet(
                    "QProgressBar {background:#edf5f5; border:0; margin:10px 9px;}"
                    "QProgressBar::chunk {background:#138479; border-radius:4px;}"
                )
                self.table.setCellWidget(i, len(row), bar)
        self.table.setVisible(bool(result.rows))
        self.empty.setVisible(not result.rows)
        self.empty.setText("No matching records. Try a different branch or time period.")
