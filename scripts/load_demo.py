"""Explicit, development-only synthetic data load. Sign in as an application Admin."""

import argparse
import sys
from getpass import getpass

from app.db.connection import Database, DatabaseError
from app.services.accounts import AccountError, Accounts
from app.services.demo import load_demo
from app.services.rentals import RentalError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["dev"], required=True)
    parser.add_argument("--apply", action="store_true", required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for private sign-in.")
    try:
        db = Database.load(args.target)
        print(f"Load synthetic records into {db.name}. Existing records will be preserved.")
        accounts = Accounts(db)
        accounts.login(input("Route Admin username: "), getpass("Application password: "))
        if load_demo(accounts):
            print("Demo loaded. Open Dashboard or click Refresh.")
        else:
            print("Demo already loaded. No changes made.")
    except (AccountError, DatabaseError, RentalError) as exc:
        raise SystemExit(str(exc)) from None
    except KeyboardInterrupt, EOFError:
        raise SystemExit("Cancelled.") from None


if __name__ == "__main__":
    main()
