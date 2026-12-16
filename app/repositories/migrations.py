"""Only the reviewed, fixed v2 migration may be applied after the baseline."""

from psycopg import Connection

from app.db.connection import ROOT, DatabaseError

BASELINE = [(1, "baseline")]
UPGRADED = [*BASELINE, (2, "rental_notes")]


def check_protections(conn: Connection) -> None:
    """Reject incomplete installations even when the table and view counts still match."""
    protections = conn.execute(
        """SELECT
           (SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
            WHERE c.relnamespace='rental'::regnamespace AND NOT t.tgisinternal
              AND t.tgenabled IN ('O','A') AND t.tgname IN (
                 'booking_conversion','booking_window','fixed_booking','fixed_maintenance',
                 'fixed_rental','maintenance_window','mileage_progress','protect_accounts',
                 'protect_audit','protect_bookings','protect_ledger','protect_prices',
                 'protect_receipts','protect_rentals','protect_service','receipt_limit',
                 'rental_conversion')),
           (SELECT count(*) FROM pg_trigger t JOIN pg_constraint k ON k.oid=t.tgconstraint
            WHERE k.connamespace='rental'::regnamespace AND k.contype='f'
              AND t.tgisinternal AND t.tgenabled IN ('O','A')),
           (SELECT count(*) FROM pg_constraint WHERE connamespace='rental'::regnamespace
              AND contype='f' AND convalidated),
           (SELECT count(*) FROM pg_constraint WHERE connamespace='rental'::regnamespace
              AND contype='c' AND convalidated),
           EXISTS (SELECT FROM pg_index WHERE indexrelid=to_regclass('rental.one_open_rental')
                   AND indrelid='rental.rentals'::regclass AND indisvalid AND indisunique),
           current_setting('session_replication_role')"""
    ).fetchone()
    if protections != (17, 60, 15, 69, True, "origin"):
        raise DatabaseError("Database protections do not match the baseline. Inspect manually.")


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
    check_protections(conn)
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
