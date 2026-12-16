"""Local PostgreSQL connections. A use case owns one transaction."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
TARGETS = {"dev": "car_rental_dev", "test": "car_rental_test"}


class DatabaseError(Exception):
    """Safe for display without exposing connection strings or SQL parameters."""


class DuplicateRequest(DatabaseError):
    """A concurrent receipt owns the same request ID."""


@dataclass(frozen=True)
class Database:
    target: str
    user: str
    password: str = field(repr=False)

    @classmethod
    def load(cls, target: str) -> Database:
        values = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
        settings = {
            "DB_HOST": "localhost",
            "DB_PORT": "5433",
            "DB_NAME": TARGETS["dev"],
            "TEST_DB_NAME": TARGETS["test"],
            "DB_USER": "car_rental_user",
        }
        if target not in TARGETS or any(values.get(k) != v for k, v in settings.items()):
            raise DatabaseError("Check the local PostgreSQL settings in .env against the README.")
        user, password = values.get("DB_USER"), values.get("DB_PASSWORD")
        if not user or not password:
            raise DatabaseError("Set DB_USER and DB_PASSWORD locally before connecting.")
        return cls(target, user, password)

    @property
    def name(self) -> str:
        return TARGETS[self.target]

    @contextmanager
    def transaction(self, *, snapshot: bool = False) -> Iterator[psycopg.Connection]:
        with translate_errors():
            with psycopg.connect(
                dbname=self.name,
                host="localhost",
                hostaddr="127.0.0.1",
                port=5433,
                user=self.user,
                password=self.password,
                connect_timeout=4,
                options="-c search_path=pg_catalog,rental -c timezone=Europe/Istanbul "
                "-c lock_timeout=5000 -c statement_timeout=15000",
            ) as conn:
                conn.isolation_level = (
                    psycopg.IsolationLevel.REPEATABLE_READ
                    if snapshot
                    else psycopg.IsolationLevel.READ_COMMITTED
                )
                identity = conn.execute(
                    """SELECT current_database(), current_user, inet_server_port(),
                              current_setting('server_version_num')::int / 10000,
                              host(inet_server_addr())"""
                ).fetchone()
                if identity != (self.name, self.user, 5433, 17, "127.0.0.1"):
                    raise DatabaseError("Unexpected PostgreSQL target. No changes made.")
                yield conn


@contextmanager
def translate_errors() -> Iterator[None]:
    try:
        yield
    except UnicodeEncodeError:
        raise DatabaseError("Invalid text. Check the entered characters and try again.") from None
    except psycopg.errors.UniqueViolation as exc:
        if exc.diag.constraint_name == "payments_request_id_key":
            raise DuplicateRequest("This payment request was already recorded.") from None
        messages = {
            "extras_name_key": "That extra service already exists.",
            "users_username_key": "That username is already taken.",
            "branches_code_key": "That branch code is already in use.",
            "car_models_make_model_name_model_year_key": "That make, model and year already exist.",
            "cars_plate_key": "That license plate is already in use.",
            "customers_license_number_key": "That driving license number is already in use.",
        }
        raise DatabaseError(
            messages.get(exc.diag.constraint_name, "A unique value is already in use.")
        ) from None
    except psycopg.errors.ForeignKeyViolation:
        raise DatabaseError(
            "This record is still referenced or a selection no longer exists. Refresh and retry."
        ) from None
    except psycopg.errors.UndefinedTable:
        raise DatabaseError("Run the database setup utility for this target first.") from None
    except psycopg.IntegrityError:
        raise DatabaseError("A database integrity rule rejected the change.") from None
    except (
        psycopg.errors.LockNotAvailable,
        psycopg.errors.DeadlockDetected,
        psycopg.errors.SerializationFailure,
    ):
        raise DatabaseError("Concurrent change. Refresh the record before retrying.") from None
    except psycopg.OperationalError:
        raise DatabaseError("Check PostgreSQL 17, the local credentials and connection.") from None
    except psycopg.Error:
        raise DatabaseError("Database operation failed. Refresh before retrying.") from None
