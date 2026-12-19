"""Pure email rendering (Spanish, Colombia) for outbox events."""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    template: str
    subject: str
    body_text: str
    body_html: str


def format_cop(amount: int) -> str:
    """``$ 180.000`` (Colombian thousands separator)."""
    return "$ " + f"{amount:,}".replace(",", ".")


def format_local(at: datetime, timezone: str) -> str:
    local = at.astimezone(ZoneInfo(timezone))
    hour = local.strftime("%I:%M").lstrip("0") or "12:00"
    suffix = "a. m." if local.hour < 12 else "p. m."
    return f"{_WEEKDAYS[local.weekday()]} {local.day} de {_MONTHS[local.month - 1]}, {hour} {suffix}"


def _parse(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _html(paragraphs: list[str], studio: str) -> str:
    body = "".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)
    return (
        '<div style="font-family:system-ui,sans-serif;max-width:520px;margin:auto;color:#0f172a">'
        f'<h2 style="color:#0f766e">{html.escape(studio)}</h2>{body}'
        '<p style="color:#64748b;font-size:12px">Enviado por Aforo.</p></div>'
    )


def render(event_type: str, payload: dict[str, Any], *, name: str, studio: str, timezone: str) -> RenderedEmail | None:
    """Email for an outbox event, or ``None`` when the event produces no email."""
    greeting = f"Hola, {name.split(' ')[0]}:"
    when = format_local(_parse(payload["starts_at"]), timezone) if "starts_at" in payload else ""
    klass = payload.get("class_name", "tu clase")
    lines: list[str]
    if event_type == "booking.confirmed":
        subject = f"Reserva confirmada: {klass}"
        lines = [
            greeting,
            f"Tu cupo en {klass} el {when} está confirmado.",
            (
                "Puedes cancelar sin perder el crédito hasta el "
                f"{format_local(_parse(payload['late_cancel_from']), timezone)}."
                if "late_cancel_from" in payload
                else "Si no puedes ir, cancela a tiempo para recuperar tu crédito."
            ),
        ]
    elif event_type == "booking.cancelled":
        subject = f"Reserva cancelada: {klass}"
        if payload.get("late"):
            detail = "Fue una cancelación tardía, así que el crédito no se devuelve."
        elif payload.get("credit_refunded"):
            detail = "Te devolvimos el crédito."
        else:
            detail = "El paquete de ese crédito ya venció, por eso no se pudo devolver."
        lines = [greeting, f"Cancelamos tu reserva de {klass} del {when}.", detail]
    elif event_type == "waitlist.offered":
        subject = f"¡Se liberó un cupo en {klass}!"
        deadline = format_local(_parse(payload["offer_expires_at"]), timezone)
        lines = [
            greeting,
            f"Hay un cupo para ti en {klass} el {when}.",
            f"Acéptalo en la app antes del {deadline}; después pasará a la siguiente persona.",
        ]
    elif event_type == "waitlist.expired":
        subject = f"Tu oferta para {klass} venció"
        lines = [greeting, f"La oferta de cupo en {klass} del {when} venció y pasó a la siguiente persona."]
    elif event_type == "waitlist.closed":
        subject = f"Lista de espera cerrada: {klass}"
        lines = [
            greeting,
            f"La clase {klass} del {when} fue cancelada por el estudio, así que la lista de espera se cerró.",
        ]
    elif event_type == "session.cancelled":
        subject = f"Clase cancelada: {klass}"
        lines = [greeting, f"El estudio canceló {klass} del {when}.", "Te devolvimos el crédito a tu paquete."]
    elif event_type == "purchase.created":
        subject = f"Compra registrada: {payload['package_name']}"
        expires = format_local(_parse(payload["expires_at"]), timezone)
        lines = [
            greeting,
            f"Registramos tu compra de {payload['package_name']} por {format_cop(int(payload['amount_cop']))}.",
            f"Tienes {payload['credits']} créditos que vencen el {expires}.",
        ]
    elif event_type == "credits.expiring":
        subject = "Tus créditos están por vencer"
        expires = format_local(_parse(payload["expires_at"]), timezone)
        lines = [
            greeting,
            f"Te quedan {payload['credits']} créditos que vencen el {expires}. ¡Reserva tu próxima clase!",
        ]
    elif event_type == "credits.expired":
        subject = "Algunos créditos vencieron"
        lines = [greeting, f"Vencieron {payload['credits']} créditos de un paquete anterior."]
    elif event_type == "client.blocked":
        subject = "Reservas en pausa por inasistencias"
        until = format_local(_parse(payload["blocked_until"]), timezone)
        lines = [
            greeting,
            f"Acumulaste {payload['no_shows']} inasistencias, así que no podrás reservar hasta el {until}.",
            "Si crees que es un error, habla con el estudio.",
        ]
    else:
        return None
    return RenderedEmail(
        template=event_type, subject=subject, body_text="\n\n".join(lines), body_html=_html(lines, studio)
    )
