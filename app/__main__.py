"""Start the local development desktop."""

import sys

from PyQt6.QtWidgets import QApplication, QMessageBox

from app.db.connection import Database, DatabaseError
from app.services.accounts import Accounts
from app.ui.window import Window


def main() -> int:
    app = QApplication(sys.argv)
    try:
        db = Database.load("dev")
    except DatabaseError as exc:
        QMessageBox.critical(None, "Configuration required", str(exc))
        return 1
    window = Window(Accounts(db))
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
