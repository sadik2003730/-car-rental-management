"""Apply the reviewed baseline once. Never drop or replace existing objects."""

import argparse
import os
import subprocess
from pathlib import Path

from app.db.connection import ROOT, TARGETS, Database, DatabaseError

PSQL = Path(r"C:\Program Files\PostgreSQL\17\bin\psql.exe")


def installed(db: Database) -> bool:
    with db.transaction() as conn:
        if not conn.execute("SELECT to_regnamespace('rental')").fetchone()[0]:
            return False
        version = conn.execute(
            "SELECT version, name FROM rental.schema_migrations ORDER BY version"
        ).fetchall()
        counts = conn.execute(
            """SELECT count(*) FILTER (WHERE relkind='r'), count(*) FILTER (WHERE relkind='v')
               FROM pg_class WHERE relnamespace='rental'::regnamespace"""
        ).fetchone()
        if version != [(1, "baseline")] or counts != (13, 5):
            raise DatabaseError("Unrecognized schema or version. Inspect it manually.")
        return True


def run_psql(db: Database, script: Path, *variables: str) -> None:
    """Run a reviewed script in one transaction using the pinned local client."""
    if not PSQL.is_file():
        raise DatabaseError("PostgreSQL 17 psql was not found.")
    child_env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "DB_"))}
    child_env.update(PGPASSWORD=db.password, PGHOSTADDR="127.0.0.1", PGCONNECT_TIMEOUT="5")
    version = subprocess.run(  # noqa: S603
        [PSQL, "--version"], capture_output=True, env=child_env, timeout=10
    )
    if not version.stdout.startswith(b"psql (PostgreSQL) 17."):
        raise DatabaseError("The client must be PostgreSQL 17 psql.")
    result = subprocess.run(  # noqa: S603
        [
            PSQL,
            "-X",
            "-w",
            "-1",
            "-h",
            "localhost",
            "-p",
            "5433",
            "-U",
            db.user,
            "-d",
            db.name,
            "-v",
            "ON_ERROR_STOP=1",
            "-v",
            f"expected={db.name}",
            *variables,
            "-f",
            script,
        ],
        env=child_env,
        capture_output=True,
        timeout=60,
    )
    if result.returncode:
        raise DatabaseError("psql failed. Check access, the target and the baseline scripts.")


def setup(db: Database) -> str:
    if installed(db):
        return "Baseline already installed"
    run_psql(db, ROOT / "sql" / "baseline.sql")
    if not installed(db):
        raise DatabaseError("Baseline verification failed.")
    return "Baseline installed and verified"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=TARGETS, required=True)
    args = parser.parse_args()
    try:
        db = Database.load(args.target)
        print(f"{db.name}: {setup(db)}")
    except DatabaseError as exc:
        raise SystemExit(str(exc)) from None
    except OSError, subprocess.TimeoutExpired:
        raise SystemExit("Could not run psql. Check the local PostgreSQL 17 client.") from None


if __name__ == "__main__":
    main()
