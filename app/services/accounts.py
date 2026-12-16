"""One instance per desktop session. Never trust a role supplied by the UI."""

import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
from psycopg import Connection

from app.db.connection import Database, DatabaseError
from app.repositories import accounts as repo
from app.repositories import migrations
from app.repositories.accounts import Event, User

HASHER = PasswordHasher(type=Type.ID)
_DUMMY = HASHER.hash(secrets.token_urlsafe(32))
ROLES = ("Staff", "Admin")
MIN_LENGTH = 12


class AccountError(Exception):
    """A validation or authentication error safe to display."""


class AccessDenied(AccountError):
    """The operation is unavailable for this session."""


class SessionChanged(AccessDenied):
    """The desktop must discard the protected view."""


def validate(username: str, name: str, role: str) -> tuple[str, str]:
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,64}", username):
        raise AccountError("Use 3–64 letters (a–z), digits, dots, underscores or hyphens.")
    if not name.strip() or len(name.strip()) > 100 or not name.strip().isprintable():
        raise AccountError("Enter a display name of up to 100 characters.")
    if role not in ROLES:
        raise AccountError("Choose Admin or Staff.")
    return username, name.strip()


def encode(password: str) -> str:
    if len(password) < MIN_LENGTH or not password.strip():
        raise AccountError(f"Use at least {MIN_LENGTH} characters for the password.")
    try:
        return HASHER.hash(password)
    except UnicodeEncodeError:
        raise AccountError("Check the characters in the password.") from None


def bootstrap(db: Database, username: str, name: str, password: str) -> User:
    username, name = validate(username, name, "Admin")
    encoded = encode(password)
    with db.transaction() as conn:
        repo.serialize(conn)
        if not repo.exists(conn):
            user = repo.insert(conn, username, name, "Admin", encoded)
            repo.record(conn, None, "bootstrap", user.id, new_role=user.role, new_active=True)
            return user
        repo.record(conn, None, "bootstrap", None, "denied")
    raise AccessDenied("Accounts already exist. Initial setup is closed.")


class Accounts:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._uid: int | None = None

    def logout(self) -> None:
        self._uid = None

    def login(self, username: str, password: str) -> User:
        self.logout()
        username = username.strip().lower()
        with self._db.transaction() as conn:
            entry = repo.credential(conn, username)
        encoded = entry[1] if entry else _DUMMY
        failure = AccountError("Invalid username or password.")
        try:
            HASHER.verify(encoded, password)
        except VerificationError, InvalidHashError, UnicodeEncodeError:
            raise failure from None
        if not entry:
            raise failure
        replacement = HASHER.hash(password) if HASHER.check_needs_rehash(encoded) else None
        with self._db.transaction() as conn:
            if replacement:
                repo.serialize(conn)
            user = repo.by_id(conn, entry[0])
            if not user or not user.is_active or repo.credential(conn, username) != entry:
                raise failure
            if replacement:
                repo.rehash(conn, user.id, encoded, replacement)
        self._uid = user.id
        return user

    def _actor(self, conn: Connection, *, admin: bool = False) -> User:
        user = repo.by_id(conn, self._uid) if self._uid is not None else None
        if not user or not user.is_active:
            self.logout()
            raise SessionChanged("Your session has ended. Please sign in again.")
        if admin and user.role != "Admin":
            raise SessionChanged("Administrator access is required.")
        return user

    def current(self) -> User:
        with self._db.transaction() as conn:
            return self._actor(conn)

    @contextmanager
    def operation_as_user(
        self, *, admin: bool = False, snapshot: bool = False
    ) -> Iterator[tuple[Connection, int]]:
        """Keep the active employee row locked for the entire operational use case."""
        with self._db.transaction(snapshot=snapshot) as conn:
            actor = self._actor(conn, admin=admin)
            if actor.role not in ROLES:
                raise AccessDenied("An active Staff or Admin account is required.")
            yield conn, actor.id

    @contextmanager
    def operation(self, *, snapshot: bool = False) -> Iterator[Connection]:
        with self.operation_as_user(snapshot=snapshot) as (conn, _):
            yield conn

    def list_users(self) -> list[User]:
        with self._db.transaction() as conn:
            self._actor(conn, admin=True)
            return repo.users(conn)

    def audit(self) -> list[Event]:
        with self._db.transaction() as conn:
            self._actor(conn, admin=True)
            return repo.history(conn)

    @contextmanager
    def _attempt(
        self, action: str, target: int | None = None, *, version: int | None = None
    ) -> Iterator[None]:
        actor_id = self._uid
        try:
            yield
        except (AccountError, DatabaseError) as exc:
            if actor_id is not None:
                outcome = "denied" if isinstance(exc, AccessDenied) else "failed"
                try:
                    with self._db.transaction() as conn:
                        known = target if target and repo.by_id(conn, target) else None
                        repo.record(conn, actor_id, action, known, outcome, schema_version=version)
                except DatabaseError:
                    raise DatabaseError("Change failed. Audit logging is unavailable.") from None
            raise

    @contextmanager
    def _change(self) -> Iterator[tuple[Connection, int]]:
        with self._db.transaction() as conn:
            repo.serialize(conn)
            actor = self._actor(conn, admin=True)
            yield conn, actor.id

    def upgrade(self) -> bool:
        """Reauthorize and audit the reviewed upgrade inside its transaction."""
        with self._attempt("upgrade", version=2), self._change() as (conn, actor):
            if not migrations.apply_notes(conn, actor):
                return False
            repo.record(conn, actor, "upgrade", None, schema_version=2)
            return True

    def create(self, username: str, name: str, role: str, password: str) -> User:
        with self._attempt("create_user"):
            # Hash outside both transactions, then reauthorize under the mutation lock.
            with self._db.transaction() as conn:
                self._actor(conn, admin=True)
            username, name = validate(username, name, role)
            encoded = encode(password)
            with self._change() as (conn, uid):
                user = repo.insert(conn, username, name, role, encoded)
                repo.record(conn, uid, "create_user", user.id, new_role=role, new_active=True)
                return user

    def edit(self, previous: User, username: str, name: str, role: str, *, active: bool) -> User:
        action = "edit_user"
        if previous.role != role:
            action = "set_role"
        elif previous.is_active != active:
            action = "set_active"
        with self._attempt(action, previous.id), self._change() as (conn, uid):
            old = repo.by_id(conn, previous.id)
            if not old or old != previous:
                raise AccountError("This account changed. Refresh the list before editing.")
            username, name = validate(username, name, role)
            if not isinstance(active, bool):
                raise AccountError("Invalid account status.")
            if old.role == "Admin" and old.is_active and (role != "Admin" or not active):
                if not repo.other_admin(conn, old.id):
                    raise AccessDenied("Keep at least one active Admin.")
            if (username, name, role, active) == (
                old.username,
                old.display_name,
                old.role,
                old.is_active,
            ):
                return old
            user = repo.update(conn, old.id, username, name, role, active)
            if (old.username, old.display_name) != (username, name):
                repo.record(conn, uid, "edit_user", old.id)
            if old.role != role:
                repo.record(conn, uid, "set_role", old.id, old_role=old.role, new_role=role)
            if old.is_active != active:
                repo.record(
                    conn, uid, "set_active", old.id, old_active=old.is_active, new_active=active
                )
            return user
