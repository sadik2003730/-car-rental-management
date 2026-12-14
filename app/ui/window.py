"""PyQt6 presentation. Database operations go through the session service."""

from functools import partial
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtSvgWidgets import QSvgWidget
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.db.connection import DatabaseError
from app.services.accounts import AccessDenied, AccountError, Accounts, User
from app.services.catalog import Catalog
from app.ui.admin import AdminPage, UserEditor
from app.ui.catalog import CatalogPage
from app.ui.rentals import RentalsPage
from app.ui.schedule import SchedulePage
from app.ui.theme import PATHS, STYLE, button, icon, label, password_field

ADMIN = ("User Management", "Administration")
ART = str(Path(__file__).with_name("coast.svg"))


class Login(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("white")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        panel = QFrame()
        panel.setObjectName("panel")
        brand = QVBoxLayout(panel)
        brand.setContentsMargins(0, 0, 0, 0)
        brand.addStretch()
        title = label("Route  /  Rental", "brand")
        title.setStyleSheet("font-size: 34px; padding-left: 44px;")
        brand.addWidget(title)
        detail = label("Car rental management", "inverse")
        detail.setStyleSheet("padding-left: 46px; font-size: 16px;")
        brand.addWidget(detail)
        art = QSvgWidget(ART)
        art.setFixedHeight(418)
        brand.addWidget(art)
        brand.addStretch()
        row.addWidget(panel, 9)
        form = QWidget()
        form.setFixedWidth(354)
        box = QVBoxLayout(form)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addStretch()
        box.addWidget(label("TEAM ACCESS", "caption"))
        box.addWidget(label("Welcome back", "heading"))
        box.addWidget(label("Sign in to your rental workspace.", "muted"))
        box.addSpacing(21)
        box.addWidget(label("Username"))
        self.username = QLineEdit()
        self.username.setAccessibleName("Username")
        self.username.setPlaceholderText("Enter your username")
        self.username.setMaxLength(64)
        box.addWidget(self.username)
        box.addSpacing(4)
        box.addWidget(label("Password"))
        self.password = password_field()
        self.password.setPlaceholderText("Enter your password")
        box.addWidget(self.password)
        self.show_password = QCheckBox("Show password")
        self.show_password.toggled.connect(self.reveal)
        box.addWidget(self.show_password)
        box.addSpacing(10)
        self.submit = button("Sign in")
        self.submit.setMinimumHeight(44)
        box.addWidget(self.submit)
        self.error = label("", "error")
        self.error.setMinimumHeight(48)
        self.error.setWordWrap(True)
        box.addWidget(self.error)
        box.addStretch()
        side = QHBoxLayout()
        side.addStretch()
        side.addWidget(form)
        side.addStretch()
        row.addLayout(side, 11)
        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.submit.click)

    def reveal(self, visible: bool) -> None:
        self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )


class Window(QMainWindow):
    def __init__(self, accounts: Accounts) -> None:
        super().__init__()
        self.accounts = accounts
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Route  ·  Car rental management")
        self.resize(1120, 760)
        self.setMinimumSize(900, 620)
        self.logout()

    def logout(self, message: str = "") -> None:
        self.accounts.logout()
        self.nav: dict[str, QPushButton] = {}
        self.page = None
        self.login = Login()
        self.login.error.setText(message)
        self.login.submit.clicked.connect(self.sign_in)
        self.setCentralWidget(self.login)
        self.login.username.setFocus()

    def sign_in(self) -> None:
        form = self.login
        form.show_password.setChecked(False)
        try:
            user = self.accounts.login(form.username.text(), form.password.text())
        except (AccountError, DatabaseError) as exc:
            form.error.setText(str(exc))
            form.password.setFocus()
            return
        finally:
            form.password.clear()
        self.shell(user)
        self.navigate("Dashboard")

    def shell(self, user: User) -> None:
        self.user = user
        frame = QWidget()
        frame.setObjectName("page")
        body = QHBoxLayout(frame)
        body.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(236)
        left = QVBoxLayout(panel)
        left.setContentsMargins(14, 22, 14, 18)
        left.setSpacing(7)
        left.addWidget(label("  Route  /  Rental", "brand"))
        left.addSpacing(15)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        links = QWidget()
        links.setObjectName("panel")
        nav = QVBoxLayout(links)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(3)
        self.nav = {}
        for name in PATHS:
            if name == "Sign out" or (name in ADMIN and user.role != "Admin"):
                continue
            if name in ("Dashboard", "User Management"):
                nav.addWidget(
                    label("   WORKSPACE" if name == "Dashboard" else "   ACCESS", "caption")
                )
            link = button("   " + name, "nav")
            link.setCheckable(True)
            link.setIcon(icon(name))
            link.setIconSize(QSize(19, 19))
            link.clicked.connect(partial(self.navigate, name))
            nav.addWidget(link)
            self.nav[name] = link
        nav.addStretch()
        scroll.setWidget(links)
        left.addWidget(scroll, 1)
        info = label("   " + user.display_name, "inverse")
        info.setToolTip(user.display_name)
        left.addWidget(info)
        left.addWidget(label("   " + user.role.upper(), "caption"))
        self.sign_out = button("   Sign out", "nav")
        self.sign_out.setIcon(icon("Sign out"))
        self.sign_out.clicked.connect(lambda: self.logout())
        left.addWidget(self.sign_out)
        body.addWidget(panel)
        self.content = QVBoxLayout()
        self.content.setContentsMargins(28, 30, 34, 32)
        body.addLayout(self.content, 1)
        self.setCentralWidget(frame)

    def navigate(self, name: str) -> None:
        try:
            user = self.accounts.current()
            if user != self.user:
                self.shell(user)
            if name not in self.nav:
                name = "Dashboard"
            if name in ADMIN:
                page = AdminPage(self.accounts, audit=name == "Administration")
                page.refresh.clicked.connect(partial(self.navigate, name))
                page.load()
                if name == "User Management":
                    page.add_user.clicked.connect(lambda: self.edit_user(None))
                    for i, person in enumerate(page.people):
                        edit = button("Edit", "secondary")
                        edit.clicked.connect(partial(self.edit_user, person))
                        page.table.setCellWidget(i, 4, edit)
                self.page = page
            elif name in ("Fleet", "Customers", "Extras"):
                catalog = CatalogPage(
                    Catalog(self.accounts), customers=name == "Customers", extras=name == "Extras"
                )
                catalog.signed_out.connect(self.logout)
                self.page = catalog
            elif name in ("Rentals", "Payments"):
                page = RentalsPage(self.accounts, payments=name == "Payments")
                page.signed_out.connect(self.logout)
                page.reservations_requested.connect(partial(self.navigate, "Reservations"))
                self.page = page
            elif name in ("Reservations", "Maintenance"):
                page = SchedulePage(self.accounts, maintenance=name == "Maintenance")
                page.signed_out.connect(self.logout)
                self.page = page
            else:
                self.page = self.overview(name)
        except (AccessDenied, DatabaseError) as exc:
            self.logout(str(exc))
            return
        while self.content.count():
            previous = self.content.takeAt(0).widget()
            previous.hide()
            previous.deleteLater()
        self.content.addWidget(self.page)
        for key, link in self.nav.items():
            link.setChecked(key == name)

    def edit_user(self, user: User | None) -> None:
        dialog = UserEditor(self, self.accounts, user)
        dialog.exec()
        dialog.deleteLater()
        self.navigate("User Management")

    def overview(self, name: str) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(16)
        box.addWidget(label(name, "heading"))
        card = QFrame()
        card.setObjectName("card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(25, 25, 25, 25)
        inner.setSpacing(13)
        if name == "Dashboard":
            inner.addWidget(label("SIGNED IN  /  " + self.user.role.upper(), "caption"))
            greeting = label(f"Welcome, {self.user.display_name}", "subheading")
            greeting.setWordWrap(True)
            inner.addWidget(greeting)
            if self.user.role == "Admin":
                inner.addWidget(label("Manage team access or review recent changes.", "muted"))
                actions = QHBoxLayout()
                for dest, title in zip(ADMIN, ("Manage users", "View audit log"), strict=True):
                    btn = button(title, "secondary" if dest == "Administration" else "")
                    btn.clicked.connect(partial(self.navigate, dest))
                    actions.addWidget(btn)
                actions.addStretch()
                inner.addLayout(actions)
            else:
                inner.addWidget(label("Open Fleet or Customers to manage rental records.", "muted"))
        else:
            inner.addWidget(label("Coming soon", "subheading"))
            inner.addWidget(label(f"{name} will be available in a later release.", "muted"))
        box.addWidget(card)
        box.addStretch()
        return page

    def closeEvent(self, event: QCloseEvent) -> None:
        self.accounts.logout()
        super().closeEvent(event)
