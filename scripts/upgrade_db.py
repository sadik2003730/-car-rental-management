"""Open a private Admin prompt to install the reviewed development upgrade."""

import argparse

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from app.db.connection import Database, DatabaseError
from app.services.accounts import Accounts
from app.ui.admin import UpgradeDialog
from app.ui.theme import STYLE


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["dev"], required=True)
    args = parser.parse_args()
    try:
        db = Database.load(args.target)
    except DatabaseError as exc:
        raise SystemExit(str(exc)) from None
    app = QApplication([])
    app.setStyleSheet(STYLE)
    dialog = UpgradeDialog(Accounts(db), db.name)
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    if not dialog.exec():
        raise SystemExit("Upgrade cancelled.")
    print("Schema v2 verified.")


if __name__ == "__main__":
    main()
