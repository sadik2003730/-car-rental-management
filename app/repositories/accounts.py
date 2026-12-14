"""Handwritten account and administrative history queries."""

from dataclasses import dataclass
from datetime import datetime

from psycopg import Connection
from psycopg.rows import class_row


@dataclass(frozen=True)
class User:
    id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    updated_at: datetime


@dataclass(frozen=True)
class Event:
    occurred_at: datetime
    actor: str | None
    action: str
    target: str | None
    outcome: str
    old_role: str | None
    new_role: str | None
    old_active: bool | None
    new_active: bool | None
    schema_version: int | None


def serialize(conn: Connection) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(454, 2)")


def exists(conn: Connection) -> bool:
    return conn.execute("SELECT EXISTS (SELECT FROM users)").fetchone()[0]


def credential(conn: Connection, username: str) -> tuple[int, str] | None:
    return conn.execute(
        "SELECT id, password_hash FROM users WHERE username = %s AND is_active", (username,)
    ).fetchone()


def by_id(conn: Connection, uid: int) -> User | None:
    with conn.cursor(row_factory=class_row(User)) as cursor:
        return cursor.execute(
            """SELECT id, username, display_name, role, is_active, updated_at
               FROM users WHERE id = %s FOR SHARE""",
            (uid,),
        ).fetchone()


def rehash(conn: Connection, uid: int, old: str, new: str) -> None:
    conn.execute(
        """UPDATE users SET password_hash = %s, updated_at = clock_timestamp()
           WHERE id = %s AND password_hash = %s""",
        (new, uid, old),
    )


def users(conn: Connection) -> list[User]:
    with conn.cursor(row_factory=class_row(User)) as cursor:
        return cursor.execute(
            """SELECT id, username, display_name, role, is_active, updated_at
               FROM users ORDER BY username"""
        ).fetchall()


def other_admin(conn: Connection, uid: int) -> bool:
    return conn.execute(
        "SELECT EXISTS (SELECT FROM users WHERE role='Admin' AND is_active AND id <> %s)",
        (uid,),
    ).fetchone()[0]


def insert(conn: Connection, username: str, name: str, role: str, encoded: str) -> User:
    with conn.cursor(row_factory=class_row(User)) as cursor:
        return cursor.execute(
            """INSERT INTO users (username, display_name, role, password_hash)
               VALUES (%s, %s, %s, %s)
               RETURNING id, username, display_name, role, is_active, updated_at""",
            (username, name, role, encoded),
        ).fetchone()


def update(conn: Connection, uid: int, username: str, name: str, role: str, active: bool) -> User:
    with conn.cursor(row_factory=class_row(User)) as cursor:
        return cursor.execute(
            """UPDATE users SET username = %s, display_name = %s, role = %s,
                      is_active = %s, updated_at = clock_timestamp() WHERE id = %s
               RETURNING id, username, display_name, role, is_active, updated_at""",
            (username, name, role, active, uid),
        ).fetchone()


def record(
    conn: Connection,
    actor: int | None,
    action: str,
    target: int | None,
    outcome: str = "success",
    *,
    old_role: str | None = None,
    new_role: str | None = None,
    old_active: bool | None = None,
    new_active: bool | None = None,
    schema_version: int | None = None,
) -> None:
    conn.execute(
        """INSERT INTO admin_audit_log
           (actor_id,action,target_user_id,outcome,old_role,new_role,old_active,new_active,
            schema_version) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            actor,
            action,
            target,
            outcome,
            old_role,
            new_role,
            old_active,
            new_active,
            schema_version,
        ),
    )


def history(conn: Connection) -> list[Event]:
    with conn.cursor(row_factory=class_row(Event)) as cursor:
        return cursor.execute(
            """SELECT e.occurred_at, a.username AS actor, e.action, t.username AS target,
                      e.outcome, e.old_role, e.new_role, e.old_active, e.new_active,
                      e.schema_version
               FROM admin_audit_log e
               LEFT JOIN users a ON a.id = e.actor_id
               LEFT JOIN users t ON t.id = e.target_user_id
               ORDER BY e.occurred_at DESC, e.id DESC"""
        ).fetchall()
