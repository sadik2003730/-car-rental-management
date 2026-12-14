"""Scheduling queries. Writers must lock the car before reading its commitments."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from psycopg import Connection
from psycopg.rows import class_row


@dataclass(frozen=True)
class AvailableCar:
    id: int
    plate: str
    model: str
    daily_rate: Decimal


@dataclass(frozen=True)
class Reservation:
    id: int
    car_id: int
    branch_id: int
    branch: str
    branch_code: str
    customer: str
    plate: str
    starts_at: datetime
    ends_at: datetime
    status: str
    review_required: bool
    delayed: bool
    in_window: bool
    rental_id: int | None
    picked_up_at: datetime | None
    due_at: datetime | None
    returned_at: datetime | None
    total_charge: Decimal | None

    @property
    def reservation_id(self) -> int:
        return self.id


@dataclass(frozen=True)
class Maintenance:
    id: int
    car_id: int
    plate: str
    description: str
    starts_at: datetime
    ends_at: datetime
    completed_at: datetime | None
    completion_notes: str | None
    status: str


def now(conn: Connection) -> datetime:
    return conn.execute("SELECT clock_timestamp()").fetchone()[0]


def lock_car(conn: Connection, car_id: int) -> int | None:
    row = conn.execute("SELECT branch_id FROM cars WHERE id=%s FOR UPDATE", (car_id,)).fetchone()
    return row[0] if row else None


def available(
    conn: Connection,
    branch_id: int,
    start: datetime,
    end: datetime,
    model_id: int | None = None,
    *,
    car_id: int | None = None,
    exclude_booking: int | None = None,
) -> list[AvailableCar]:
    with conn.cursor(row_factory=class_row(AvailableCar)) as cur:
        return cur.execute(
            """SELECT c.id,c.plate,concat_ws(' ',m.make,m.model_name,m.model_year) AS model,
                      m.daily_rate
               FROM cars c JOIN car_models m ON m.id=c.model_id
               WHERE c.is_active AND c.branch_id=%(branch)s
                 AND (%(model)s::bigint IS NULL OR c.model_id=%(model)s)
                 AND (%(car)s::bigint IS NULL OR c.id=%(car)s)
                 AND NOT EXISTS (
                     SELECT FROM reservations b WHERE b.car_id=c.id AND b.status='confirmed'
                     AND b.id IS DISTINCT FROM %(exclude)s
                     AND b.starts_at < %(end)s AND %(start)s < b.ends_at)
                 AND NOT EXISTS (
                     SELECT FROM rentals r WHERE r.car_id=c.id AND r.returned_at IS NULL
                     AND (r.due_at <= statement_timestamp()
                          OR (r.picked_up_at < %(end)s AND %(start)s < r.due_at)))
                 AND NOT EXISTS (
                     SELECT FROM maintenance_records w
                     WHERE w.car_id=c.id AND w.completed_at IS NULL
                     AND (w.ends_at <= statement_timestamp()
                          OR (w.starts_at < %(end)s AND %(start)s < w.ends_at)))
               ORDER BY m.make,m.model_name,c.plate""",
            dict(
                branch=branch_id,
                model=model_id,
                car=car_id,
                start=start,
                end=end,
                exclude=exclude_booking,
            ),
        ).fetchall()


def book(
    conn: Connection, car_id: int, branch_id: int, customer_id: int, start: datetime, end: datetime
) -> int:
    return conn.execute(
        """INSERT INTO reservations(car_id,branch_id,customer_id,starts_at,ends_at,created_at)
           VALUES (%s,%s,%s,%s,%s,clock_timestamp()) RETURNING id""",
        (car_id, branch_id, customer_id, start, end),
    ).fetchone()[0]


# Share live warnings with customer history. An open delay has no known upper bound.
def reservations(conn: Connection, customer_id: int | None = None) -> list[Reservation]:
    with conn.cursor(row_factory=class_row(Reservation)) as cur:
        return cur.execute(
            """SELECT b.id,b.car_id,b.branch_id,s.name AS branch,s.code AS branch_code,
               u.full_name AS customer,c.plate,b.starts_at,b.ends_at,
               b.status,b.review_required,
               b.starts_at <= statement_timestamp() AND statement_timestamp() < b.ends_at
                   AS in_window,
               b.status='confirmed' AND (
                 EXISTS (SELECT FROM rentals r WHERE r.car_id=b.car_id
                         AND r.returned_at IS NULL AND r.due_at <= statement_timestamp()
                         AND r.due_at < b.ends_at)
                 OR EXISTS (SELECT FROM maintenance_records w WHERE w.car_id=b.car_id
                            AND w.completed_at IS NULL AND w.ends_at <= statement_timestamp()
                            AND w.ends_at < b.ends_at)
               ) AS delayed,h.id AS rental_id,h.picked_up_at,h.due_at,h.returned_at,h.total_charge
               FROM reservations b JOIN cars c ON c.id=b.car_id
               JOIN customers u ON u.id=b.customer_id JOIN branches s ON s.id=b.branch_id
               LEFT JOIN rentals h ON h.reservation_id=b.id
               WHERE %s::bigint IS NULL OR b.customer_id=%s
               ORDER BY b.starts_at DESC,b.id DESC""",
            (customer_id, customer_id),
        ).fetchall()


def lock_booking(conn: Connection, booking_id: int, car_id: int) -> tuple | None:
    return conn.execute(
        """SELECT branch_id,starts_at,ends_at,review_required FROM reservations
           WHERE id=%s AND car_id=%s AND status='confirmed' FOR UPDATE""",
        (booking_id, car_id),
    ).fetchone()


def cancel(conn: Connection, booking_id: int) -> bool:
    return (
        conn.execute(
            """UPDATE reservations SET status='cancelled',cancelled_at=clock_timestamp(),
                                  review_required=false
           WHERE id=%s AND status='confirmed'
           AND NOT EXISTS (SELECT FROM rentals WHERE reservation_id=%s)""",
            (booking_id, booking_id),
        ).rowcount
        == 1
    )


def clear_review(conn: Connection, booking_id: int) -> bool:
    return (
        conn.execute(
            """UPDATE reservations SET review_required=false
           WHERE id=%s AND status='confirmed' AND review_required
             AND ends_at > clock_timestamp()""",
            (booking_id,),
        ).rowcount
        == 1
    )


def maintenance(conn: Connection, car_id: int | None) -> list[Maintenance]:
    with conn.cursor(row_factory=class_row(Maintenance)) as cur:
        return cur.execute(
            """SELECT w.id,w.car_id,c.plate,w.description,w.starts_at,w.ends_at,
                      w.completed_at,w.completion_notes,
                      CASE WHEN w.completed_at IS NOT NULL THEN 'Completed'
                           WHEN w.ends_at <= statement_timestamp() THEN 'Overdue'
                           WHEN w.starts_at <= statement_timestamp() THEN 'In progress'
                           ELSE 'Scheduled' END AS status
               FROM maintenance_records w JOIN cars c ON c.id=w.car_id
               WHERE %s::bigint IS NULL OR w.car_id=%s
               ORDER BY w.completed_at IS NULL DESC,w.starts_at DESC,w.id DESC""",
            (car_id, car_id),
        ).fetchall()


def schedule(
    conn: Connection, car_id: int, start: datetime, end: datetime, description: str
) -> int:
    return conn.execute(
        """INSERT INTO maintenance_records(car_id,starts_at,ends_at,description)
           VALUES (%s,%s,%s,%s) RETURNING id""",
        (car_id, start, end, description),
    ).fetchone()[0]


def lock_confirmed(conn: Connection, car_id: int) -> None:
    conn.execute(
        """SELECT id FROM reservations WHERE car_id=%s AND status='confirmed'
           ORDER BY id FOR UPDATE""",
        (car_id,),
    )


def lock_work(conn: Connection, work_id: int, car_id: int) -> tuple[datetime, datetime] | None:
    lock_confirmed(conn, car_id)
    return conn.execute(
        """SELECT starts_at,ends_at FROM maintenance_records
           WHERE id=%s AND car_id=%s AND completed_at IS NULL FOR UPDATE""",
        (work_id, car_id),
    ).fetchone()


def finish(conn: Connection, work_id: int, completed: datetime, notes: str | None) -> bool:
    return (
        conn.execute(
            """UPDATE maintenance_records SET completed_at=%s,completion_notes=%s
           WHERE id=%s AND completed_at IS NULL""",
            (completed, notes, work_id),
        ).rowcount
        == 1
    )


def flag_delay(conn: Connection, car_id: int, due: datetime, released: datetime) -> int:
    return conn.execute(
        """UPDATE reservations SET review_required=true
           WHERE car_id=%s AND status='confirmed' AND ends_at > %s AND starts_at < %s""",
        (car_id, due, released),
    ).rowcount
