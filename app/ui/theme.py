"""Common controls and the Route desktop palette."""

from datetime import datetime
from zoneinfo import ZoneInfo

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QLabel, QLineEdit, QPushButton

STYLE = """
QWidget { font-family: "Segoe UI", Arial; font-size: 14px; color: #152b42; }
QMainWindow, QDialog, #page { background: #f4f7fa; }
#white { background: white; }
#card { background: white; border-radius: 13px; border: 1px solid #dde5ed; }
QLabel { background: transparent; }
#heading { font-size: 29px; font-weight: 700; }
#subheading { font-size: 18px; font-weight: 600; }
#muted { color: #556a80; }
#caption { font-size: 11px; font-weight: 700; letter-spacing: 1px; color: #59768a; }
#brand { color: white; font-size: 22px; font-weight: 700; }
#inverse { color: #b6c9d8; }
#error { color: #ad3147; }
#panel { background: #10293e; }
#panel QLabel#caption { color: #8caabe; }
QPushButton { background: #086a66; color: white; font-weight: 600; padding: 10px 17px;
              border: 0; border-radius: 7px; }
QPushButton:hover { background: #075652; }
QPushButton:pressed { background: #044843; }
QPushButton:focus { border: 1px solid #51bea9; }
QPushButton#secondary { background: white; border: 1px solid #cad7e0; color: #244355; }
QPushButton#secondary:hover { background: #edf6f5; }
QPushButton#danger { background: #fff3ef; color: #a33b30; }
QPushButton#danger:hover { background: #ffdfd6; }
QPushButton:disabled, QPushButton#danger:disabled, QPushButton#secondary:disabled {
    background: #f3f6f8; color: #8392a0; border: 1px solid #e0e7ed; }
QTabBar::tab { background: transparent; padding: 10px 17px; color: #526c82;
               border-bottom: 2px solid #dce5ec; font-weight: 600; }
QTabBar::tab:selected { color: #086a66; border-bottom: 3px solid #086a66; }
QTabBar::tab:hover { background: #e8f3f2; }
QTabWidget::pane { border: 1px solid #dce5ec; background: white; }
QPushButton#nav { background: transparent; text-align: left; font-weight: 500;
                   padding: 9px 12px; color: #d7e5ed; }
QPushButton#nav:hover { background: #1c3d56; }
QPushButton#nav:checked { background: #116560; color: white; font-weight: 600; }
QLineEdit, QComboBox, QDateTimeEdit, QPlainTextEdit {
    background: white; padding: 10px; border: 1px solid #bfcedb;
    border-radius: 7px; selection-background-color: #126f6b; }
QLineEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #097973; }
QComboBox QAbstractItemView { background: white; selection-background-color: #126f6b; }
QTableWidget { background: white; border: 0; outline: 0;
               selection-background-color: #daf1ed; selection-color: #0e4849; }
QTableWidget::item { padding: 7px; border-bottom: 1px solid #edf1f6; }
QHeaderView::section { background: #eef3f7; color: #425c73; border: none;
                       padding: 10px 7px; font-weight: 600; }
"""

PATHS = {
    "Dashboard": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "Fleet": "M3 16v-5l3-7h12l3 7v5H3z M4 11h16 M6 14h2 M16 14h2 M5 17v3 M19 17v3",
    "Customers": "M3 20v-2q0-5 6-5t6 5v2 M9 10a3.5 3.5 0 1 1 .01 0 M16 4q6 3 0 6 M17 14q4 1 4 6",
    "Reservations": "M3 6h18v15H3z M7 3v5 M17 3v5 M3 11h18 M8 15h2 M14 15h2",
    "Rentals": "M15 3a6 6 0 1 1-3 11l-7 7H2v-4l7-7a6 6 0 0 1 6-7 M16 8h1",
    "Maintenance": "M4 20l9-9q-2-8 6-8l-4 4 3 3 4-4q0 8-7 7l-9 9z",
    "Extras": "M4 5h16v15H4z M12 9v7 M8 12.5h8",
    "Payments": "M2 5h20v14H2z M2 10h20 M6 15h4",
    "Reports": "M3 3v18h18 M8 16v-5 M13 16V5 M18 16V9",
    "User Management": "M2 20q0-7 7-7t7 7 M9 10a4 4 0 1 1 .01 0 M19 7v6 M16 10h6",
    "Administration": "M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M8 11l3 3 5-6",
    "Sign out": "M10 4H4v16h6 M9 12h12 M16 7l5 5-5 5",
}


def stamp(value: datetime) -> str:
    return value.astimezone(ZoneInfo("Europe/Istanbul")).strftime("%d %b %Y  %H:%M")


def icon(name: str) -> QIcon:
    image = QPixmap()
    image.loadFromData(
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">'
            '<path fill="none" stroke="#d7eeef" stroke-width="1.65" stroke-linejoin="round" '
            f'stroke-linecap="round" d="{PATHS[name]}"/></svg>'
        ).encode(),
        "SVG",
    )
    return QIcon(image)


def label(text: str, style: str = "") -> QLabel:
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setObjectName(style)
    return item


def button(text: str, style: str = "") -> QPushButton:
    item = QPushButton(text)
    item.setObjectName(style)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    return item


def password_field() -> QLineEdit:
    item = QLineEdit()
    item.setEchoMode(QLineEdit.EchoMode.Password)
    item.setAccessibleName("Password")
    return item
