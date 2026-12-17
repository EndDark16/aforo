"""Fixed, fictitious demo data (Colombian names, @example.com emails)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Literal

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


CLIENTS = tuple(Person(n, _slug_email(n), f"31{i:08d}") for i, n in enumerate(_CLIENT_NAMES, start=10))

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


def class_for_slot(weekday: int, slot_index: int) -> int:
    """Deterministic rotation so each day mixes the four class types."""
    return (weekday + slot_index) % len(CLASS_TYPES)


def demo_email_for(role: DemoRole) -> str:
    if role == "owner":
        return OWNER.email
    if role == "coach":
        return COACHES[0].email
    return DEMO_CLIENT.email
