"""One-time local bootstrap. No default credentials or password arguments."""

import sys
from getpass import getpass

from app.db.connection import Database, DatabaseError
from app.services.accounts import AccountError, bootstrap


def main() -> None:
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for secure password entry.")
    try:
        db = Database.load("dev")
        print(f"Initial Admin · {db.name}")
        username = input("Username: ")
        name = input("Display name: ")
        password = getpass("Password (12+ characters): ")
        if password != getpass("Repeat password: "):
            raise SystemExit("Passwords do not match.")
        bootstrap(db, username, name, password)
        print("Admin created. Sign in with the desktop application.")
    except (DatabaseError, AccountError) as exc:
        raise SystemExit(str(exc)) from None
    except KeyboardInterrupt, EOFError:
        raise SystemExit("Cancelled.") from None


if __name__ == "__main__":
    main()
