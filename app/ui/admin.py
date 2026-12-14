"""User editor, audited schema upgrade and read-only audit history."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.db.connection import DatabaseError
from app.services.accounts import (
    MIN_LENGTH,
    ROLES,
    AccessDenied,
    AccountError,
    Accounts,
    Event,
    User,
)
from app.ui.theme import button, label, password_field


class UpgradeDialog(QDialog):
    """Local administrator sign-in for the operator utility."""

    def __init__(self, accounts: Accounts, database: str) -> None:
        super().__init__()
        self.accounts = accounts
        self.setWindowTitle("Route · Administrator upgrade")
        self.setFixedWidth(480)
        box = QVBoxLayout(self)
        box.setContentsMargins(26, 24, 26, 24)
        box.setSpacing(12)
        box.addWidget(label(database, "caption"))
        box.addWidget(label("Enable rental notes", "heading"))
        text = label(
            "Sign in with your Route Admin account to install version 2. "
            "This adds a nullable notes field and records the upgrade.",
            "muted",
        )
        text.setWordWrap(True)
        box.addWidget(text)
        self.username = QLineEdit()
        self.username.setPlaceholderText("Application Admin username")
        self.password = password_field()
        self.password.setPlaceholderText("Application password")
        box.addWidget(self.username)
        box.addWidget(self.password)
        self.error = label("", "error")
        self.error.setWordWrap(True)
        box.addWidget(self.error)
        submit = button("Sign in and upgrade")
        submit.setDefault(True)
        submit.clicked.connect(self.apply)
        box.addWidget(submit)

    def apply(self) -> None:
        try:
            self.accounts.login(self.username.text(), self.password.text())
            self.accounts.upgrade()
        except (DatabaseError, AccountError) as exc:
            self.error.setText(str(exc))
            return
        finally:
            self.password.clear()
            self.accounts.logout()
        self.accept()


class UserEditor(QDialog):
    def __init__(self, parent: QWidget, accounts: Accounts, user: User | None) -> None:
        super().__init__(parent)
        self.accounts = accounts
        self.user = user
        self.setWindowTitle("Edit account" if user else "New account")
        self.setFixedWidth(420)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(10)
        box.addWidget(label(self.windowTitle(), "heading"))
        self.name = QLineEdit(user.display_name if user else "")
        self.username = QLineEdit(user.username if user else "")
        self.role = QComboBox()
        self.role.addItems(ROLES)
        for title, widget in (
            ("Display name", self.name),
            ("Username", self.username),
            ("Account role", self.role),
        ):
            box.addWidget(label(title))
            widget.setAccessibleName(title)
            box.addWidget(widget)
        if user:
            self.active = QCheckBox("Account active")
            self.active.setChecked(user.is_active)
            self.role.setCurrentText(user.role)
            box.addWidget(self.active)
        else:
            self.password = password_field()
            self.confirm = password_field()
            self.confirm.setAccessibleName("Repeat password")
            box.addWidget(label(f"Password · at least {MIN_LENGTH} characters"))
            box.addWidget(self.password)
            box.addWidget(label("Repeat password"))
            box.addWidget(self.confirm)
        self.error = label("", "error")
        self.error.setWordWrap(True)
        box.addWidget(self.error)
        actions = QHBoxLayout()
        cancel = button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        cancel.setAutoDefault(False)
        actions.addWidget(cancel)
        self.save = button("Save changes" if user else "Create account")
        self.save.setDefault(True)
        self.save.clicked.connect(self.submit)
        actions.addWidget(self.save)
        box.addLayout(actions)

    def submit(self) -> None:
        fields = (self.username.text(), self.name.text(), self.role.currentText())
        try:
            if self.user:
                self.accounts.edit(self.user, *fields, active=self.active.isChecked())
            else:
                if self.password.text() != self.confirm.text():
                    self.error.setText("Passwords do not match.")
                    return
                self.accounts.create(*fields, self.password.text())
        except (AccountError, DatabaseError) as exc:
            self.error.setText(str(exc))
            if isinstance(exc, AccessDenied):
                self.error.setFocus()
            return
        self.accept()


def describe(event: Event) -> str:
    if event.schema_version is not None:
        return f"Version {event.schema_version}"
    if event.old_role:
        return f"{event.old_role} → {event.new_role}"
    if event.new_role:
        return event.new_role
    if event.new_active is not None:
        return "Activated" if event.new_active else "Deactivated"
    return "—"


class AdminPage(QWidget):
    def __init__(self, accounts: Accounts, *, audit: bool) -> None:
        super().__init__()
        self.accounts = accounts
        self.is_audit = audit
        self.people: list[User] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label("Administrative audit" if audit else "User management", "heading"))
        layout.addWidget(
            label(
                "Account and system changes · Istanbul time"
                if audit
                else "Manage sign-in access, account details and roles.",
                "muted",
            )
        )
        actions = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter events…" if audit else "Search accounts…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_rows)
        actions.addWidget(self.search)
        self.refresh = button("Refresh", "secondary")
        actions.addWidget(self.refresh)
        if audit:
            self.upgrade = button("Upgrade to v2", "secondary")
            self.upgrade.clicked.connect(self.apply_upgrade)
            actions.addWidget(self.upgrade)
        else:
            self.add_user = button("+   Add user")
            actions.addWidget(self.add_user)
        layout.addLayout(actions)
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        self.table = QTableWidget()
        headings = (
            ["Date & time", "Actor", "Action", "Account", "Details", "Outcome"]
            if audit
            else ["Display name", "Username", "Role", "Status", ""]
        )
        self.table.setColumnCount(len(headings))
        self.table.setHorizontalHeaderLabels(headings)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(55)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setMinimumSectionSize(94)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1 if audit else 0, QHeaderView.ResizeMode.Stretch)
        box.addWidget(self.table)
        self.count = label("", "muted")
        box.addWidget(self.count)
        layout.addWidget(card, 1)

    def apply_upgrade(self) -> None:
        if (
            QMessageBox.question(
                self,
                "Database upgrade",
                "Apply version 2 to enable internal rental notes?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            changed = self.accounts.upgrade()
            self.load()
        except (AccountError, DatabaseError) as exc:
            QMessageBox.warning(self, "Upgrade", str(exc))
            return
        self.count.setText("Version 2 installed." if changed else "Version 2 already installed.")

    def load(self) -> None:
        rows = []
        if self.is_audit:
            for event in self.accounts.audit():
                rows.append(
                    [
                        event.occurred_at.strftime("%d %b %Y  %H:%M"),
                        event.actor or "System",
                        event.action.replace("_", " ").title(),
                        event.target or "—",
                        describe(event),
                        event.outcome.title(),
                    ]
                )
        else:
            self.people = self.accounts.list_users()
            rows = [
                [p.display_name, p.username, p.role, "Active" if p.is_active else "Inactive"]
                for p in self.people
            ]
        self.table.clearContents()
        self.table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if col == len(values) - 1:
                    item.setForeground(
                        QColor("#087768" if value in ("Active", "Success") else "#a34737")
                    )
                self.table.setItem(row, col, item)
        self.filter_rows()

    def filter_rows(self) -> None:
        query = self.search.text().casefold().strip()
        count = 0
        for row in range(self.table.rowCount()):
            visible = any(
                query in item.text().casefold()
                for col in range(self.table.columnCount())
                if (item := self.table.item(row, col)) is not None
            )
            self.table.setRowHidden(row, not visible)
            count += int(visible)
        self.count.setText(
            f"{count} of {self.table.rowCount()} " + ("events" if self.is_audit else "accounts")
        )
