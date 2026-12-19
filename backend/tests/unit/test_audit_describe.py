"""Audit sentences (audit I15)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.modules.audit.describe import Context, describe, short_when

WHEN = datetime(2026, 12, 19, 11, 0, tzinfo=UTC)  # sáb 19 dic, 6:00 a. m. in Bogotá


def ctx(**overrides: object) -> Context:
    base: dict[str, object] = {
        "actor": "Laura Gómez",
        "actor_id": "owner",
        "subject": "Valentina Ríos",
        "subject_id": "client",
        "class_name": "Funcional",
        "starts_at": WHEN,
        "object_name": None,
        "timezone": "America/Bogota",
    }
    base.update(overrides)
    return Context(**base)  # type: ignore[arg-type]


def test_short_when_is_colombian_and_twelve_hour() -> None:
    assert short_when(WHEN, "America/Bogota") == "sáb 19 dic 6:00 a. m."


@pytest.mark.parametrize(
    ("action", "before", "after", "overrides", "sentence"),
    [
        (
            "waitlist.joined",
            None,
            {"position": 4},
            {"actor_id": "client"},
            "Valentina Ríos se unió a la lista de espera de Funcional · sáb 19 dic 6:00 a. m. (puesto 4)",
        ),
        (
            "booking.confirmed",
            None,
            {"source": "client"},
            {"actor_id": "client"},
            "Valentina Ríos reservó Funcional · sáb 19 dic 6:00 a. m.",
        ),
        (
            "booking.confirmed",
            None,
            {"source": "staff"},
            {},
            "Laura Gómez reservó Funcional · sáb 19 dic 6:00 a. m. para Valentina Ríos",
        ),
        (
            "booking.cancelled",
            {"status": "confirmed"},
            {"status": "cancelled_late", "credit_refunded": False},
            {"actor_id": "client"},
            "Valentina Ríos canceló su reserva de Funcional · sáb 19 dic 6:00 a. m. (tarde, sin devolver el crédito)",
        ),
        (
            "attendance.marked",
            {"status": "confirmed"},
            {"status": "no_show"},
            {},
            "Laura Gómez marcó que Valentina Ríos no asistió a Funcional · sáb 19 dic 6:00 a. m.",
        ),
        (
            "purchase.created",
            None,
            {"package": "8 clases", "amount_cop": 140000, "method": "nequi"},
            {"class_name": None, "starts_at": None},
            "Laura Gómez vendió el paquete 8 clases a Valentina Ríos por $ 140.000 (Nequi)",
        ),
        (
            "template.created",
            None,
            {"weekday": 0, "start_time": "18:30:00"},
            {"object_name": "Yoga", "starts_at": None},
            "Laura Gómez agregó el horario de Yoga de los lunes a las 6:30 p. m.",
        ),
        (
            "package.updated",
            {"price_cop": 100000, "credits": 4},
            {"price_cop": 120000, "credits": 5},
            {"object_name": "4 clases"},
            "Laura Gómez modificó el paquete 4 clases: cambió precio y créditos",
        ),
        (
            "studio.updated",
            {"policies": {"cancel_cutoff_hours": 6, "block_days": 7}},
            {"policies": {"cancel_cutoff_hours": 12, "block_days": 7}},
            {},
            "Laura Gómez cambió los ajustes del estudio: cambió límite de cancelación",
        ),
        ("schedule.generated", None, {"created": 1}, {}, "Laura Gómez publicó 1 clase del horario"),
        ("member.password_reset", None, None, {}, "Laura Gómez restableció la contraseña de Valentina Ríos"),
        ("something.new", None, None, {"actor": None}, "El sistema: something.new"),
    ],
)
def test_each_action_reads_as_a_sentence(
    action: str,
    before: dict[str, object] | None,
    after: dict[str, object] | None,
    overrides: dict[str, object],
    sentence: str,
) -> None:
    assert describe(action, before, after, ctx(**overrides)) == sentence
