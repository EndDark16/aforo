"""Fixed, fictitious demo data (Colombian names, @example.com emails)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

DEMO_SLUG = "pulso-demo"
DEMO_STUDIO_NAME = "Pulso Studio (demo)"
DEMO_PASSWORD = "pulso-demo-2026"  # noqa: S105 - public password of fictitious demo users
DemoRole = Literal["client", "coach", "owner"]


@dataclass(frozen=True, slots=True)
class Person:
    full_name: str
    email: str
    phone: str


OWNER = Person("Laura Gómez", "laura.gomez@example.com", "3001234567")
COACHES = (
    Person("Andrés Restrepo", "andres.restrepo@example.com", "3012345678"),
    Person("Camila Ortiz", "camila.ortiz@example.com", "3023456789"),
)
_CLIENT_NAMES = (
    "Valentina Ríos",
    "Santiago Herrera",
    "Mariana López",
    "Juan Pablo Castro",
    "Daniela Moreno",
    "Sebastián Vargas",
    "Isabella Martínez",
    "Mateo Rodríguez",
    "Sofía Ramírez",
    "Nicolás Torres",
    "Gabriela Sánchez",
    "Felipe Jiménez",
    "Luciana Rojas",
    "Tomás Mejía",
    "Paula Cárdenas",
    "Alejandro Muñoz",
    "Manuela Pineda",
    "David Quintero",
    "Laura Valencia",
    "Samuel Ospina",
    "Antonia Duque",
    "Emilio Salazar",
    "Juliana Arango",
    "Martín Gutiérrez",
)


def _slug_email(name: str) -> str:
    table = str.maketrans("áéíóúñü", "aeiounu")
    parts = name.lower().translate(table).split()
    return f"{parts[0]}.{parts[-1]}@example.com"


# More clients joined as the studio grew; names are combined deterministically.
_MORE_FIRST = (
    "Valeria",
    "Andrés",
    "Catalina",
    "Esteban",
    "Natalia",
    "Julián",
    "Carolina",
    "Miguel",
    "Alejandra",
    "Ricardo",
    "Verónica",
    "Camilo",
    "Lorena",
    "Óscar",
    "Paola",
    "Diego",
    "Mónica",
    "Jorge",
    "Ángela",
    "Hernán",
    "Diana",
)
_MORE_LAST = (
    "Becerra",
    "Zapata",
    "Franco",
    "Londoño",
    "Cifuentes",
    "Echeverri",
    "Montoya",
    "Bedoya",
    "Agudelo",
    "Correa",
    "Patiño",
    "Uribe",
    "Serna",
    "Henao",
)
_MORE_NAMES = tuple(
    f"{_MORE_FIRST[i % len(_MORE_FIRST)]} {_MORE_LAST[(i * 5 + i // len(_MORE_FIRST)) % len(_MORE_LAST)]}"
    for i in range(42)
)
CLIENTS = tuple(Person(n, _slug_email(n), f"31{i:08d}") for i, n in enumerate(_CLIENT_NAMES + _MORE_NAMES, start=10))

# The client used for one-click demo login; the seed keeps it unblocked with credits.
DEMO_CLIENT = CLIENTS[0]
# A second client used by the two-client E2E flow (cancel -> offer -> accept).
DEMO_CLIENT_B = CLIENTS[1]


@dataclass(frozen=True, slots=True)
class ClassSpec:
    name: str
    description: str
    capacity: int
    duration_min: int
    color: str


CLASS_TYPES = (
    ClassSpec("Spinning", "Cardio en bicicleta con música a todo volumen.", 12, 45, "#0f766e"),
    ClassSpec("Funcional", "Fuerza y movilidad con peso corporal y kettlebells.", 10, 50, "#b45309"),
    ClassSpec("Yoga", "Vinyasa suave para todos los niveles.", 14, 60, "#7c3aed"),
    ClassSpec("HIIT", "Intervalos de alta intensidad, 40 minutos que pasan volando.", 8, 40, "#be123c"),
)

PACKAGES = (
    ("4 clases", 4, 30, 80_000),
    ("8 clases", 8, 30, 140_000),
    ("12 clases", 12, 45, 190_000),
)

SLOTS = (time(6, 0), time(7, 0), time(12, 0), time(18, 0), time(19, 0))
WEEKDAYS = range(0, 6)  # Monday..Saturday


# ---------------------------------------------------------------- history shape

OPENED_DAYS_AGO = 182  # six months of history, so the 12-month revenue chart has data
RECENT_DAYS = 31  # replayed through the real services (no-show window, heat map, audit trail)
RECEPTION_HOURS = (6, 21)  # sales happen at the front desk, 6:00 a. m. to 9:00 p. m.
BOOKING_HOURS = (6, 22)  # people book from 6:00 a. m. to 10:00 p. m.
MIN_LEAD = timedelta(hours=1, minutes=5)  # bookings close an hour before class
MAX_LEAD = timedelta(days=6, hours=20)  # bookings open seven days before

ClientKind = Literal["demo", "regular", "expiring", "blocked"]


@dataclass(frozen=True, slots=True)
class ClientProfile:
    person: Person
    weekly: int  # classes per week, on average
    hours: tuple[int, ...]  # preferred class hours (local)
    package_index: int  # the package this client usually buys
    joined_days_ago: int
    left_days_ago: int | None  # stopped coming (their last credits expire)
    kind: ClientKind


_HOUR_GROUPS = ((6, 7), (12,), (18, 19), (6, 7, 18, 19), (12, 18, 19))


def _package_for(weekly: int) -> int:
    return 0 if weekly <= 1 else 1 if weekly == 2 else 2


def build_profiles(clients: tuple[Person, ...] = CLIENTS, seed: int = 2026) -> tuple[ClientProfile, ...]:
    """Deterministic habits for every demo client.

    The first clients joined at the opening and the rest over the months, so the business grows.
    Three recent clients bought a package and barely came (credits about to expire), one regular
    keeps missing classes (blocked for no-shows) and a few stopped coming months ago.
    """
    rng = random.Random(seed)  # noqa: S311 - deterministic fictitious data, not security
    profiles: list[ClientProfile] = []
    expiring = {len(clients) - 1, len(clients) - 2, len(clients) - 3}
    blocked = 15  # Alejandro Muñoz
    for i, person in enumerate(clients):
        weekly = rng.choices((1, 2, 3, 4), weights=(10, 30, 40, 20))[0]
        hours = rng.choices(_HOUR_GROUPS, weights=(3, 1, 2, 2, 1))[0]
        kind: ClientKind = "regular"
        left: int | None = None
        if i == 0:
            kind, weekly, hours, joined = "demo", 3, (6, 7, 18, 19), OPENED_DAYS_AGO - 3
        elif i in expiring:
            kind, weekly, joined = "expiring", 1, 27 + (i % 3)
        elif i == blocked:
            kind, weekly, hours, joined = "blocked", 3, (18, 19), OPENED_DAYS_AGO - 20
        elif i < 24:
            joined = OPENED_DAYS_AGO - rng.randint(0, 21)
        else:
            joined = rng.randint(RECENT_DAYS + 5, OPENED_DAYS_AGO - 40)
        if kind == "regular" and i % 11 == 7 and joined - 30 > RECENT_DAYS + 15:
            left = rng.randint(RECENT_DAYS + 15, joined - 30)  # came for a month or more, then stopped
        package = 1 if kind == "expiring" else _package_for(weekly)
        profiles.append(ClientProfile(person, weekly, hours, package, joined, left, kind))
    return tuple(profiles)


def latest_within(at: datetime, tz: ZoneInfo, hours: tuple[int, int]) -> datetime:
    """The latest moment at or before ``at`` that falls inside ``[open, close)`` local hours."""
    local = at.astimezone(tz)
    opens, closes = hours
    if opens <= local.hour < closes:
        return at
    day = local.date() if local.hour >= closes else local.date() - timedelta(days=1)
    return datetime.combine(day, time(closes - 1, 50), tz)


def moment_between(
    lo: datetime, hi: datetime, tz: ZoneInfo, hours: tuple[int, int], rng: random.Random
) -> datetime | None:
    """A random moment in ``[lo, hi]`` inside local ``hours``; ``None`` if there is none."""
    if hi < lo:
        return None
    span = (hi - lo).total_seconds()
    for _ in range(40):
        candidate = lo + timedelta(seconds=rng.uniform(0, span))
        if hours[0] <= candidate.astimezone(tz).hour < hours[1]:
            return candidate.replace(microsecond=0)
    fallback = latest_within(hi, tz, hours)
    return fallback if fallback >= lo else None


def booking_moment(
    starts_at: datetime, *, not_before: datetime, not_after: datetime, tz: ZoneInfo, rng: random.Random
) -> datetime | None:
    """When a client books a class: 1 hour to 7 days ahead, at a reasonable hour."""
    lo = max(starts_at - MAX_LEAD, not_before)
    hi = min(starts_at - MIN_LEAD, not_after)
    # Most people book one to three days ahead; try that range first.
    soon = moment_between(max(lo, starts_at - timedelta(days=3)), hi, tz, BOOKING_HOURS, rng)
    if soon is not None and rng.random() < 0.7:
        return soon
    return moment_between(lo, hi, tz, BOOKING_HOURS, rng) or soon


def sale_moment(before: datetime, *, not_before: datetime, tz: ZoneInfo, rng: random.Random) -> datetime:
    """When the front desk sold a package needed for a booking at ``before``."""
    picked = moment_between(
        max(not_before, before - timedelta(days=2)), before - timedelta(minutes=5), tz, RECEPTION_HOURS, rng
    )
    return picked if picked is not None else max(not_before, before - timedelta(minutes=5))


def class_for_slot(weekday: int, slot_index: int) -> int:
    """Deterministic rotation so each day mixes the four class types."""
    return (weekday + slot_index) % len(CLASS_TYPES)


def demo_email_for(role: DemoRole) -> str:
    if role == "owner":
        return OWNER.email
    if role == "coach":
        return COACHES[0].email
    return DEMO_CLIENT.email
