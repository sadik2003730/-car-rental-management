"""Rental and payment SQL. Callers own the transaction and acquire locks in order."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import class_row

from app.repositories.catalog import Extra


@dataclass(frozen=True)
class Terms:
    mileage_km: int
    daily_rate: Decimal
    license_expires_on: date
    plate: str
    customer: str


@dataclass(frozen=True)
class Rental:
    id: int
    reservation_id: int
    car_id: int
    plate: str
    branch_id: int
    branch: str
    customer: str
    picked_up_at: datetime
    due_at: datetime
    pickup_km: int
    daily_rate: Decimal
    mileage_km: int
    returned_at: datetime | None
    return_km: int | None
    total_charge: Decimal | None
    paid: Decimal
    balance: Decimal | None
    overdue: bool
    internal_notes: str | None


@dataclass(frozen=True)
class Line:
    name: str
    quantity: int
    unit_price: Decimal


@dataclass(frozen=True)
class Receipt:
    id: int
    rental_id: int
    amount: Decimal
    paid_at: datetime
    method: str
    recorded_by: int
    request_id: UUID


def terms(conn: Connection, booking_id: int, car_id: int) -> Terms | None:
    with conn.cursor(row_factory=class_row(Terms)) as cur:
        return cur.execute(
            """SELECT c.mileage_km,m.daily_rate,u.license_expires_on,c.plate,u.full_name AS customer
               FROM reservations b JOIN customers u ON u.id=b.customer_id
               JOIN cars c ON c.id=b.car_id JOIN car_models m ON m.id=c.model_id
               WHERE b.id=%s AND b.car_id=%s AND b.status='confirmed'
               FOR SHARE OF m,u""",
            (booking_id, car_id),
        ).fetchone()


def active_extras(conn: Connection, ids: list[int] | None = None) -> list[Extra]:
    with conn.cursor(row_factory=class_row(Extra)) as cur:
        return cur.execute(
            """SELECT id,name,unit_price,is_active FROM extras
               WHERE is_active AND (%s::bigint[] IS NULL OR id=ANY(%s::bigint[]))
               ORDER BY id FOR SHARE""",
            (ids, ids),
        ).fetchall()


def has_open_rental(conn: Connection, car_id: int) -> bool:
    return conn.execute(
        "SELECT EXISTS(SELECT FROM rentals WHERE car_id=%s AND returned_at IS NULL)", (car_id,)
    ).fetchone()[0]


def convert(
    conn: Connection, booking_id: int, car_id: int, at: datetime, km: int, rate: Decimal
) -> int | None:
    return_id = conn.execute(
        """WITH converted AS (
             UPDATE reservations SET status='converted'
             WHERE id=%s AND car_id=%s AND status='confirmed' AND NOT review_required
             RETURNING id,car_id,ends_at)
           INSERT INTO rentals(reservation_id,car_id,picked_up_at,due_at,pickup_km,daily_rate)
           SELECT id,car_id,%s,ends_at,%s,%s FROM converted RETURNING id""",
        (booking_id, car_id, at, km, rate),
    ).fetchone()
    return return_id[0] if return_id else None


def save_lines(
    conn: Connection, rental_id: int, extras: list[Extra], quantities: dict[int, int]
) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO rental_extras(rental_id,extra_id,quantity,unit_price)
               VALUES (%s,%s,%s,%s)""",
            [(rental_id, e.id, quantities[e.id], e.unit_price) for e in extras],
        )


def set_mileage(conn: Connection, car_id: int, km: int) -> None:
    conn.execute("UPDATE cars SET mileage_km=%s WHERE id=%s", (km, car_id))


def rentals(conn: Connection, rental_id: int | None = None) -> list[Rental]:
    with conn.cursor(row_factory=class_row(Rental)) as cur:
        return cur.execute(
            """SELECT r.id,r.reservation_id,r.car_id,c.plate,b.branch_id,s.code AS branch,
                      u.full_name AS customer,r.picked_up_at,r.due_at,r.pickup_km,r.daily_rate,
                      c.mileage_km,r.returned_at,r.return_km,r.total_charge,p.paid,
                      r.total_charge-p.paid AS balance,
                      r.returned_at IS NULL AND r.due_at<=statement_timestamp() AS overdue,
                      to_jsonb(r)->>'internal_notes' AS internal_notes
               FROM rentals r JOIN reservations b ON b.id=r.reservation_id
               JOIN branches s ON s.id=b.branch_id JOIN cars c ON c.id=r.car_id
               JOIN customers u ON u.id=b.customer_id
               CROSS JOIN LATERAL (
                   SELECT coalesce(sum(amount),0) AS paid FROM payments WHERE rental_id=r.id
               ) p
               WHERE %s::bigint IS NULL OR r.id=%s
               ORDER BY r.returned_at IS NULL DESC,r.picked_up_at DESC,r.id DESC""",
            (rental_id, rental_id),
        ).fetchall()


def update_notes(conn: Connection, row: Rental, notes: str | None) -> bool:
    result = conn.execute(
        """UPDATE rentals SET internal_notes=%s
           WHERE id=%s AND car_id=%s AND returned_at IS NULL
             AND internal_notes IS NOT DISTINCT FROM %s""",
        (notes, row.id, row.car_id, row.internal_notes),
    )
    return result.rowcount == 1


def lines(conn: Connection, rental_id: int) -> list[Line]:
    with conn.cursor(row_factory=class_row(Line)) as cur:
        return cur.execute(
            """SELECT e.name,l.quantity,l.unit_price FROM rental_extras l
               JOIN extras e ON e.id=l.extra_id WHERE l.rental_id=%s ORDER BY l.extra_id""",
            (rental_id,),
        ).fetchall()


def lock_rental(conn: Connection, rental_id: int, car_id: int | None = None) -> bool:
    return (
        conn.execute(
            """SELECT id FROM rentals WHERE id=%s AND (%s::bigint IS NULL OR car_id=%s)
           FOR UPDATE""",
            (rental_id, car_id, car_id),
        ).fetchone()
        is not None
    )


def close(conn: Connection, rental_id: int, at: datetime, km: int, total: Decimal) -> bool:
    result = conn.execute(
        """UPDATE rentals SET returned_at=%s,return_km=%s,total_charge=%s
           WHERE id=%s AND returned_at IS NULL""",
        (at, km, total, rental_id),
    )
    return result.rowcount == 1


def receipts(conn: Connection, rental_id: int) -> list[Receipt]:
    with conn.cursor(row_factory=class_row(Receipt)) as cur:
        return cur.execute(
            """SELECT id,rental_id,paid_at,amount,method,recorded_by,request_id FROM payments
               WHERE rental_id=%s ORDER BY paid_at DESC,id DESC""",
            (rental_id,),
        ).fetchall()


def receipt(conn: Connection, key: UUID) -> Receipt | None:
    with conn.cursor(row_factory=class_row(Receipt)) as cur:
        return cur.execute(
            """SELECT id,rental_id,paid_at,amount,method,recorded_by,request_id FROM payments
               WHERE request_id=%s""",
            (key,),
        ).fetchone()


def add_receipt(
    conn: Connection, rental_id: int, amount: Decimal, method: str, actor: int, key: UUID
) -> Receipt:
    with conn.cursor(row_factory=class_row(Receipt)) as cur:
        return cur.execute(
            """INSERT INTO payments(rental_id,amount,method,recorded_by,request_id)
               VALUES (%s,%s,%s,%s,%s)
               RETURNING id,rental_id,paid_at,amount,method,recorded_by,request_id""",
            (rental_id, amount, method, actor, key),
        ).fetchone()
