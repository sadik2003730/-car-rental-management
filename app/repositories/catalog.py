"""Fleet and customer records. Every call uses the caller's transaction."""

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal

from psycopg import Connection
from psycopg.rows import class_row

from app.repositories.schedule import Reservation as History
from app.repositories.schedule import reservations


@dataclass(frozen=True)
class Branch:
    code: str
    name: str
    address: str
    phone: str | None = None
    id: int | None = None


@dataclass(frozen=True)
class Model:
    make: str
    model_name: str
    model_year: int
    daily_rate: Decimal
    id: int | None = None


@dataclass(frozen=True)
class Vehicle:
    plate: str
    branch_id: int
    model_id: int
    mileage_km: int
    is_active: bool = True
    id: int | None = None


@dataclass(frozen=True)
class Customer:
    full_name: str
    phone: str
    license_number: str
    license_expires_on: date
    email: str | None = None
    id: int | None = None


@dataclass(frozen=True)
class Extra:
    name: str
    unit_price: Decimal
    is_active: bool = True
    id: int | None = None


type Record = Branch | Model | Vehicle | Customer | Extra


# Only fixed statements can be selected. Search treats SQL wildcard characters literally.
_LIST = {
    Extra: """SELECT id,name,unit_price,is_active FROM extras
              WHERE strpos(lower(name),lower(%s))>0 ORDER BY name""",
    Branch: """SELECT id, code, name, address, phone FROM branches
               WHERE strpos(lower(concat_ws(' ',code,name,address,phone)),lower(%s)) > 0
               ORDER BY code""",
    Model: """SELECT id, make, model_name, model_year, daily_rate FROM car_models
              WHERE strpos(lower(concat_ws(' ',make,model_name,model_year,daily_rate)),
                           lower(%s)) > 0
              ORDER BY make, model_name, model_year DESC""",
    Vehicle: """SELECT c.id, c.plate, c.branch_id, c.model_id, c.mileage_km, c.is_active
                FROM cars c JOIN branches b ON b.id=c.branch_id
                JOIN car_models m ON m.id=c.model_id
                WHERE strpos(lower(concat_ws(' ', c.plate,b.code,b.name,m.make,m.model_name,
                                            m.model_year)), lower(%s)) > 0
                ORDER BY c.plate""",
    Customer: """SELECT id, full_name, phone, email, license_number, license_expires_on
                 FROM customers
                 WHERE strpos(lower(concat_ws(' ', full_name,phone,email,license_number)),
                              lower(%s)) > 0 ORDER BY full_name, id""",
}

_LOCK = {
    Extra: "SELECT id,name,unit_price,is_active FROM extras WHERE id=%s FOR UPDATE",
    Branch: "SELECT id, code, name, address, phone FROM branches WHERE id=%s FOR UPDATE",
    Model: """SELECT id, make, model_name, model_year, daily_rate FROM car_models
              WHERE id=%s FOR UPDATE""",
    Vehicle: """SELECT id, plate, branch_id, model_id, mileage_km, is_active
                FROM cars WHERE id=%s FOR UPDATE""",
    Customer: """SELECT id, full_name, phone, email, license_number, license_expires_on
                 FROM customers WHERE id=%s FOR UPDATE""",
}

_INSERT = {
    Extra: """INSERT INTO extras(name,unit_price,is_active)
              VALUES (%(name)s,%(unit_price)s,%(is_active)s) RETURNING id""",
    Branch: """INSERT INTO branches(code,name,address,phone)
               VALUES (%(code)s,%(name)s,%(address)s,%(phone)s) RETURNING id""",
    Model: """INSERT INTO car_models(make,model_name,model_year,daily_rate)
              VALUES (%(make)s,%(model_name)s,%(model_year)s,%(daily_rate)s) RETURNING id""",
    Vehicle: """INSERT INTO cars(plate,branch_id,model_id,mileage_km,is_active)
                VALUES (%(plate)s,%(branch_id)s,%(model_id)s,%(mileage_km)s,%(is_active)s)
                RETURNING id""",
    Customer: """INSERT INTO customers(full_name,phone,email,license_number,license_expires_on)
                 VALUES (%(full_name)s,%(phone)s,%(email)s,%(license_number)s,
                         %(license_expires_on)s) RETURNING id""",
}

_UPDATE = {
    Extra: """UPDATE extras SET name=%(name)s,unit_price=%(unit_price)s,is_active=%(is_active)s
              WHERE id=%(id)s RETURNING id""",
    Branch: """UPDATE branches SET code=%(code)s, name=%(name)s, address=%(address)s,
               phone=%(phone)s WHERE id=%(id)s RETURNING id""",
    Model: """UPDATE car_models SET make=%(make)s, model_name=%(model_name)s,
              model_year=%(model_year)s, daily_rate=%(daily_rate)s WHERE id=%(id)s RETURNING id""",
    Vehicle: """UPDATE cars SET plate=%(plate)s, branch_id=%(branch_id)s, model_id=%(model_id)s,
                mileage_km=%(mileage_km)s, is_active=%(is_active)s WHERE id=%(id)s RETURNING id""",
    Customer: """UPDATE customers SET full_name=%(full_name)s, phone=%(phone)s,
                 email=%(email)s, license_number=%(license_number)s,
                 license_expires_on=%(license_expires_on)s WHERE id=%(id)s RETURNING id""",
}

_DELETE = {
    Branch: "DELETE FROM branches WHERE id=%s",
    Model: "DELETE FROM car_models WHERE id=%s",
    Vehicle: "DELETE FROM cars WHERE id=%s",
    Customer: "DELETE FROM customers WHERE id=%s",
}


def records[T: Record](conn: Connection, kind: type[T], query: str = "") -> list[T]:
    with conn.cursor(row_factory=class_row(kind)) as cur:
        return cur.execute(_LIST[kind], (query.strip(),)).fetchall()


def lock(conn: Connection, previous: Record) -> Record | None:
    kind = type(previous)
    with conn.cursor(row_factory=class_row(kind)) as cur:
        return cur.execute(_LOCK[kind], (previous.id,)).fetchone()


def save(conn: Connection, item: Record) -> int:
    statements = _INSERT if item.id is None else _UPDATE
    return conn.execute(statements[type(item)], asdict(item)).fetchone()[0]


def delete(conn: Connection, item: Record) -> None:
    conn.execute(_DELETE[type(item)], (item.id,))


@dataclass(frozen=True)
class Usage:
    history: bool
    confirmed: bool
    rented: bool
    maintenance: bool


def usage(conn: Connection, vehicle_id: int) -> Usage:
    with conn.cursor(row_factory=class_row(Usage)) as cur:
        return cur.execute(
            """SELECT
              (EXISTS (SELECT FROM reservations WHERE car_id=%(car)s)
               OR EXISTS (SELECT FROM maintenance_records WHERE car_id=%(car)s)) AS history,
              EXISTS (SELECT FROM reservations WHERE car_id=%(car)s
                      AND status='confirmed') AS confirmed,
              EXISTS (SELECT FROM rentals WHERE car_id=%(car)s AND returned_at IS NULL) AS rented,
              EXISTS (SELECT FROM maintenance_records WHERE car_id=%(car)s
                      AND completed_at IS NULL) AS maintenance""",
            {"car": vehicle_id},
        ).fetchone()


def used_model(conn: Connection, model_id: int) -> bool:
    # Serialize identity edits with the vehicle locks taken by booking and maintenance inserts.
    conn.execute("SELECT id FROM cars WHERE model_id=%s ORDER BY id FOR UPDATE", (model_id,))
    return conn.execute(
        """SELECT EXISTS (SELECT FROM cars c WHERE c.model_id=%s AND
           (EXISTS (SELECT FROM reservations WHERE car_id=c.id)
            OR EXISTS (SELECT FROM maintenance_records WHERE car_id=c.id)))""",
        (model_id,),
    ).fetchone()[0]


def history(conn: Connection, customer_id: int) -> list[History]:
    return reservations(conn, customer_id) if customer_id else []
