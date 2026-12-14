"""Only the reviewed, fixed v2 migration may be applied after the baseline."""

from psycopg import Connection

from app.db.connection import ROOT, DatabaseError

BASELINE = [(1, "baseline")]
UPGRADED = [*BASELINE, (2, "rental_notes")]


def version(conn: Connection) -> int:
    entries = conn.execute("SELECT version,name FROM schema_migrations ORDER BY version").fetchall()
    column = conn.execute(
        """SELECT data_type,is_nullable,column_default FROM information_schema.columns
           WHERE table_schema='rental' AND table_name='rentals' AND column_name='internal_notes'"""
    ).fetchone()
    if entries == BASELINE and column is None:
        return 1
    if entries == UPGRADED and column == ("text", "YES", None):
        return 2
    raise DatabaseError("Schema and migration history do not match a supported version.")


def apply_notes(conn: Connection, actor: int) -> bool:
    conn.execute("SELECT pg_advisory_xact_lock(454,1)")
    if version(conn) == 2:
        return False
    try:
        ddl = (ROOT / "sql/migrations/002_rental_notes.sql").read_text(encoding="utf-8")
    except OSError:
        raise DatabaseError("The reviewed v2 migration script is missing.") from None
    conn.execute(ddl)
    conn.execute(
        "INSERT INTO schema_migrations(version,name,applied_by) VALUES (2,%s,%s)",
        ("rental_notes", actor),
    )
    if version(conn) != 2:
        raise DatabaseError("Migration verification failed.")
    return True
