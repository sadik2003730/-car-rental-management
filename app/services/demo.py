"""A repeatable synthetic scenario relative to the current Istanbul hour."""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from faker import Faker
from psycopg import Connection

from app.db.connection import DatabaseError
from app.repositories import catalog, demo, rentals, schedule
from app.services.accounts import Accounts
from app.services.catalog import Branch, Customer, Extra, Model, Vehicle
from app.services.rentals import charge

BRANCHES = [
    ("IST", "Istanbul Airport", "Istanbul", 34),
    ("ANK", "Ankara Central", "Ankara", 6),
    ("IZM", "Izmir Coast", "Izmir", 35),
    ("AYT", "Antalya Airport", "Antalya", 7),
]
MODELS = [
    ("Renault", "Clio", 2024, 1250),
    ("Toyota", "Corolla", 2025, 1750),
    ("Fiat", "Egea", 2023, 1150),
    ("Hyundai", "i20", 2024, 1320),
    ("Ford", "Focus", 2023, 1650),
    ("Peugeot", "208", 2025, 1500),
    ("Dacia", "Duster", 2024, 1850),
    ("Volkswagen", "Golf", 2024, 1980),
    ("Opel", "Corsa", 2023, 1380),
    ("Skoda", "Octavia", 2025, 2150),
    ("Kia", "Sportage", 2024, 2450),
    ("Nissan", "Qashqai", 2025, 2350),
    ("Honda", "Civic", 2023, 1920),
    ("BMW", "320i", 2025, 3850),
    ("Mercedes-Benz", "Vito", 2024, 3490),
]
EXTRAS = [
    ("Child seat", 240),
    ("Navigation", 150),
    ("Additional driver", 420),
    ("Winter kit", 350),
    ("Wi-Fi hotspot", 190),
    ("Roof rack", 250),
    ("Booster seat", 125),
    ("Phone holder", 65),
]
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)


def payment_key(index: int, part: int) -> UUID:
    return uuid5(NAMESPACE_URL, f"route.example.test/demo/v1/{index}/{part}")


def _rental(
    conn: Connection,
    actor: int,
    index: int,
    car: int,
    branch: int,
    customer: int,
    extras: list[Extra],
    anchor: datetime,
    fake: Faker,
) -> None:
    if index < 68:
        start = anchor.replace(hour=9) - DAY * (145 - index * 2) + HOUR * (index % 6)
        end = start + DAY * (1 + index % 4)
    elif index < 72:
        start = anchor - 3 * DAY
        end = anchor - HOUR * (index - 65)
    else:
        start = anchor - HOUR * (index - 70)
        end = anchor + DAY * (1 + index % 3)
    if not schedule.available(conn, branch, start, end, car_id=car):
        raise DatabaseError("Synthetic schedule conflict. Import cancelled.")
    bid = demo.booking(conn, car, branch, customer, start, end)
    terms = rentals.terms(conn, bid, car)
    picked = start + timedelta(minutes=index % 30)
    rid = rentals.convert(conn, bid, car, picked, terms.mileage_km, terms.daily_rate)
    if rid is None:
        raise DatabaseError("Synthetic conversion failed.")
    if index % 4:
        selected = [extras[index % 8]]
        if index % 3 == 0:
            selected.append(extras[(index + 1) % 8])
        rentals.save_lines(conn, rid, selected, {e.id: 1 + (index % 5 == 0) for e in selected})
    if index >= 68:
        return
    # Compute from the saved snapshots, exactly as at the return desk.
    returned = end - timedelta(minutes=index % 50)
    (row,) = rentals.rentals(conn, rid)
    bill = charge(row, returned, rentals.lines(conn, rid))
    mileage = terms.mileage_km + fake.random_int(35, 340) * bill.days
    if not rentals.close(conn, rid, returned, mileage, bill.total):
        raise DatabaseError("Synthetic return failed.")
    rentals.set_mileage(conn, car, mileage)
    if index % 9 == 8:
        return
    rentals.lock_rental(conn, rid, car)
    partial = index % 5 == 4
    split = index % 6 == 3 and not partial
    first = bill.total / 2 if partial or split else bill.total
    demo.receipt(
        conn,
        rid,
        actor,
        returned + timedelta(minutes=5),
        first,
        ("Cash", "Card", "Bank transfer")[index % 3],
        payment_key(index, 1),
    )
    if split:
        demo.receipt(
            conn, rid, actor, returned + DAY, bill.total - first, "Card", payment_key(index, 2)
        )


def load_demo(accounts: Accounts) -> bool:
    """Only the explicit development command commits. Tests use a rollback-only session."""
    with accounts.operation_as_user(admin=True) as (conn, actor):
        # The first receipt is immutable. The entire scenario commits or rolls back with it.
        if demo.already_loaded(conn, payment_key(0, 1)):
            return False
        fake = Faker("tr_TR")
        fake.seed_instance(454)
        anchor = schedule.now(conn).replace(minute=0, second=0, microsecond=0)
        branches = [
            catalog.save(conn, Branch("D-" + code, name, f"Demo Avenue {i + 1}, {city}"))
            for i, (code, name, city, _) in enumerate(BRANCHES)
        ]
        models = [
            catalog.save(conn, Model(make, name, year, Decimal(rate)))
            for make, name, year, rate in MODELS
        ]
        extra_ids = [
            catalog.save(conn, Extra("Demo · " + name, Decimal(price))) for name, price in EXTRAS
        ]
        extras = rentals.active_extras(conn, extra_ids)
        customers = [
            catalog.save(
                conn,
                Customer(
                    fake.name(),
                    f"+90 000 000 {i:04d}",
                    f"DEMO-LIC-{i:04d}",
                    anchor.date() + DAY * fake.random_int(400, 2200),
                    f"driver{i:03d}@example.test",
                ),
            )
            for i in range(100)
        ]
        cars = []
        for i in range(60):
            plate = f"{BRANCHES[i % 4][3]:02d} DEMO {i + 1:03d}"
            model = models[i if i < 15 else (i * 7) % 11]
            car = catalog.save(
                conn, Vehicle(plate, branches[i % 4], model, fake.random_int(5000, 75000))
            )
            schedule.lock_car(conn, car)
            cars.append(car)
        for i in range(80):
            _rental(
                conn, actor, i, cars[i % 60], branches[i % 4], customers[i], extras, anchor, fake
            )
        for i in range(70):
            idx = 28 + i % 32
            start = anchor - HOUR if i < 4 else anchor.replace(hour=9 + i % 9) + DAY * (1 + i // 2)
            end = start + DAY * (1 + i % 3)
            car = cars[idx]
            branch = branches[idx % 4]
            if not schedule.available(conn, branch, start, end, car_id=car):
                raise DatabaseError("Synthetic reservation conflict.")
            demo.booking(
                conn, car, branch, customers[(i + 80) % 100], start, end, cancelled=i >= 54
            )
        for i in [*range(8), *range(20, 28)]:
            if i < 8:
                start = anchor - 5 * DAY
            elif i < 24:
                start = anchor - HOUR * (8 if i == 20 else 2)
            else:
                start = anchor + (i - 23) * DAY
            end = start + 5 * HOUR
            if not schedule.available(conn, branches[i % 4], start, end, car_id=cars[i]):
                raise DatabaseError("Synthetic maintenance conflict.")
            work = schedule.schedule(
                conn,
                cars[i],
                start,
                end,
                ("Tire rotation", "Oil service", "Brake inspection", "Annual service")[i % 4],
            )
            if i < 8:
                schedule.finish(conn, work, end, "Inspection completed")
        return True
