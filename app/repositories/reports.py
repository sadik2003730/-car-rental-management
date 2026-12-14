"""REP-01 through REP-05. Group by local month and the original pickup branch."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from psycopg import Connection
from psycopg.rows import class_row


@dataclass(frozen=True)
class Dashboard:
    vehicles: int
    available: int
    active: int
    upcoming: int
    overdue: int
    outstanding: Decimal
    revenue: Decimal
    maintenance: int
    as_of: datetime


def dashboard(conn: Connection) -> Dashboard:
    with conn.cursor(row_factory=class_row(Dashboard)) as cur:
        return cur.execute(
            """SELECT count(*) AS vehicles,
                count(*) FILTER (WHERE c.is_active
                    AND NOT EXISTS (SELECT FROM reservations b WHERE b.car_id=c.id
                        AND b.status='confirmed' AND b.starts_at<=now() AND now()<b.ends_at)
                    AND NOT EXISTS (SELECT FROM rentals r WHERE r.car_id=c.id
                        AND r.returned_at IS NULL)
                    AND NOT EXISTS (SELECT FROM maintenance_records w WHERE w.car_id=c.id
                        AND w.completed_at IS NULL AND w.starts_at<=now())) AS available,
                (SELECT count(*) FROM rentals WHERE returned_at IS NULL) AS active,
                (SELECT count(*) FROM reservations
                 WHERE status='confirmed' AND starts_at>now()) AS upcoming,
                (SELECT count(*) FROM overdue_rentals) AS overdue,
                (SELECT coalesce(sum(balance),0) FROM rental_balances
                 WHERE balance>0) AS outstanding,
                (SELECT coalesce(sum(revenue),0) FROM monthly_revenue
                 WHERE payment_month=date_trunc('month',now())::date) AS revenue,
                (SELECT count(DISTINCT car_id) FROM maintenance_records
                 WHERE completed_at IS NULL AND starts_at<=now()) AS maintenance,
                now() AS as_of FROM cars c"""
        ).fetchone()


def upcoming(conn: Connection) -> list[tuple]:
    return conn.execute(
        """SELECT b.starts_at,s.code,c.plate,u.full_name FROM reservations b
           JOIN branches s ON s.id=b.branch_id JOIN cars c ON c.id=b.car_id
           JOIN customers u ON u.id=b.customer_id
           WHERE b.status='confirmed' AND b.starts_at>now()
           ORDER BY b.starts_at,b.id LIMIT 5"""
    ).fetchall()


# The revenue and popularity views have no branch dimension. Reaggregate only
# when a filter requires underlying receipts or pickups, never rental lines.
_QUERIES = {
    "Monthly revenue": """
        SELECT v.payment_month,v.revenue FROM monthly_revenue v
        WHERE %(branch)s::bigint IS NULL
          AND (%(start)s::date IS NULL OR v.payment_month >= %(start)s)
          AND (%(end)s::date IS NULL OR v.payment_month < %(end)s)
        UNION ALL
        SELECT date_trunc('month',p.paid_at)::date,sum(p.amount) FROM payments p
        JOIN rentals r ON r.id=p.rental_id JOIN reservations b ON b.id=r.reservation_id
        WHERE b.branch_id=%(branch)s
          AND (%(start)s::date IS NULL OR p.paid_at >= %(start)s)
          AND (%(end)s::date IS NULL OR p.paid_at < %(end)s)
        GROUP BY 1 ORDER BY 1 DESC""",
    "Popular car models": """
        SELECT v.make,v.model_name,v.model_year,v.pickup_count FROM popular_models v
        WHERE %(branch)s::bigint IS NULL AND %(start)s::date IS NULL AND %(end)s::date IS NULL
        UNION ALL
        SELECT v.make,v.model_name,v.model_year,count(*)
        FROM popular_models v JOIN cars c ON c.model_id=v.model_id
        JOIN rentals r ON r.car_id=c.id JOIN reservations b ON b.id=r.reservation_id
        WHERE (%(branch)s IS NOT NULL OR %(start)s IS NOT NULL OR %(end)s IS NOT NULL)
          AND (%(branch)s IS NULL OR b.branch_id=%(branch)s)
          AND (%(start)s IS NULL OR r.picked_up_at >= %(start)s)
          AND (%(end)s IS NULL OR r.picked_up_at < %(end)s)
        GROUP BY v.model_id,v.make,v.model_name,v.model_year ORDER BY 4 DESC,1,2,3""",
    "Overdue rentals": """
        SELECT v.rental_id,s.code,c.plate,u.full_name,v.due_at
        FROM overdue_rentals v JOIN branches s ON s.id=v.branch_id
        JOIN customers u ON u.id=v.customer_id JOIN cars c ON c.id=v.car_id
        WHERE (%(branch)s::bigint IS NULL OR v.branch_id=%(branch)s)
          AND (%(start)s::date IS NULL OR v.due_at >= %(start)s)
          AND (%(end)s::date IS NULL OR v.due_at < %(end)s)
        ORDER BY v.due_at,v.rental_id""",
    "Outstanding balances": """
        SELECT v.rental_id,s.code,u.full_name,v.total_charge,v.paid,v.balance
        FROM rental_balances v JOIN rentals r ON r.id=v.rental_id
        JOIN reservations b ON b.id=r.reservation_id JOIN branches s ON s.id=b.branch_id
        JOIN customers u ON u.id=b.customer_id
        WHERE v.balance>0 AND (%(branch)s::bigint IS NULL OR b.branch_id=%(branch)s)
          AND (%(start)s::date IS NULL OR r.returned_at >= %(start)s)
          AND (%(end)s::date IS NULL OR r.returned_at < %(end)s)
        ORDER BY v.balance DESC,v.rental_id""",
    "Branch activity": """
        SELECT v.pickup_month,s.code,s.name,v.pickup_count
        FROM branch_activity v JOIN branches s ON s.id=v.branch_id
        WHERE (%(branch)s::bigint IS NULL OR v.branch_id=%(branch)s)
          AND (%(start)s::date IS NULL OR v.pickup_month >= %(start)s)
          AND (%(end)s::date IS NULL OR v.pickup_month < %(end)s)
        ORDER BY v.pickup_month DESC,s.code""",
}


def report(
    conn: Connection, name: str, branch_id: int | None, start: date | None, end: date | None
) -> list[tuple]:
    return conn.execute(_QUERIES[name], dict(branch=branch_id, start=start, end=end)).fetchall()
