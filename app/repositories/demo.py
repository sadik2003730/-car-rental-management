"""Historical timestamps for the synthetic import only."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from psycopg import Connection


def already_loaded(conn: Connection, marker: UUID) -> bool:
    conn.execute("SELECT pg_advisory_xact_lock(454,3)")
    return conn.execute(
        "SELECT EXISTS(SELECT FROM payments WHERE request_id=%s)", (marker,)
    ).fetchone()[0]


def booking(
    conn: Connection,
    car: int,
    branch: int,
    customer: int,
    start: datetime,
    end: datetime,
    cancelled: bool = False,
) -> int:
    key = conn.execute(
        """INSERT INTO reservations(car_id,branch_id,customer_id,created_at,starts_at,ends_at)
           VALUES (%s,%s,%s,least(%s - interval '4 days',now()-interval '2 days'),%s,%s)
           RETURNING id""",
        (car, branch, customer, start, start, end),
    ).fetchone()[0]
    if cancelled:
        conn.execute(
            """UPDATE reservations SET status='cancelled',cancelled_at=created_at
                        + interval '1 day' WHERE id=%s""",
            (key,),
        )
    return key


def receipt(
    conn: Connection,
    rental_id: int,
    actor: int,
    paid_at: datetime,
    amount: Decimal,
    method: str,
    key: UUID,
) -> None:
    conn.execute(
        """INSERT INTO payments(rental_id,recorded_by,paid_at,amount,method,request_id)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (rental_id, actor, paid_at, amount, method, key),
    )
