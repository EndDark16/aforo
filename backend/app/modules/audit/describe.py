"""Audit rows as sentences a studio owner can read (audit I15).

The raw ``before``/``after`` snapshots stay available as technical data; this module only turns a
row plus the names the query resolved (who it concerns, which class, which package) into Spanish.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.modules.notifications.domain import format_cop

_DAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos")
_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_METHODS = {"cash": "efectivo", "transfer": "transferencia", "nequi": "Nequi", "other": "otro medio"}

# Kinds of action the audit page filters by; each is a set of action prefixes.
KINDS: dict[str, tuple[str, ...]] = {
    "bookings": ("booking.",),
    "attendance": ("attendance.",),
    "waitlist": ("waitlist.",),
    "sales": ("purchase.",),
    "clients": ("client.", "member.password_reset"),
    "schedule": ("session.", "class_type.", "template.", "schedule."),
    "packages": ("package.",),
    "team": ("coach.",),
    "settings": ("studio.",),
    "security": ("auth.",),
}

_FIELDS = {
    "name": "nombre",
    "full_name": "nombre",
    "phone": "celular",
    "email": "correo",
    "capacity": "cupo",
    "default_capacity": "cupo",
    "duration_min": "duración",
    "color": "color",
    "coach_id": "coach",
    "credits": "créditos",
    "price_cop": "precio",
    "validity_days": "vigencia",
    "active": "estado",
    "weekday": "día",
    "start_time": "hora",
    "timezone": "zona horaria",
    "cancel_cutoff_hours": "límite de cancelación",
    "offer_ttl_minutes": "tiempo para aceptar un cupo",
    "booking_opens_days": "apertura de reservas",
    "booking_closes_minutes": "cierre de reservas",
    "no_show_limit": "límite de inasistencias",
    "no_show_window_days": "ventana de inasistencias",
    "block_days": "días de bloqueo",
    "block_enabled": "bloqueo automático",
    "session_close_after_minutes": "cierre de asistencia",
}


@dataclass(frozen=True, slots=True)
class Context:
    """What the audit query resolved around a row."""

    actor: str | None
    actor_id: str | None
    subject: str | None
    subject_id: str | None
    class_name: str | None
    starts_at: datetime | None
    object_name: str | None
    timezone: str


def short_when(at: datetime, timezone: str) -> str:
    """``sáb 19 dic 6:00 a. m.``"""
    local = at.astimezone(ZoneInfo(timezone))
    hour = local.hour % 12 or 12
    suffix = "a. m." if local.hour < 12 else "p. m."
    return f"{_DAYS[local.weekday()]} {local.day} {_MONTHS[local.month - 1]} {hour}:{local.minute:02d} {suffix}"


def _clock(value: Any) -> str:
    text = str(value)
    h, m = int(text[:2]), int(text[3:5])
    return f"{h % 12 or 12}:{m:02d} {'a. m.' if h < 12 else 'p. m.'}"


def _changed(before: dict[str, Any] | None, after: dict[str, Any] | None) -> str:
    before, after = before or {}, after or {}
    policies = after.get("policies")
    if isinstance(policies, dict):
        previous = before.get("policies")
        old: dict[str, Any] = previous if isinstance(previous, dict) else {}
        keys = [k for k, v in policies.items() if old.get(k) != v]
        keys += [k for k in ("name", "timezone") if k in after]
    else:
        keys = [k for k in after if k not in {"id", "updated_at"}]
    labels = list(dict.fromkeys(_FIELDS.get(k, k.replace("_", " ")) for k in keys))
    if not labels:
        return ""
    joined = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " y " + labels[-1]
    return f": cambió {joined}"


def describe(action: str, before: dict[str, Any] | None, after: dict[str, Any] | None, ctx: Context) -> str:
    """One sentence for one audit row; unknown actions fall back to a neutral wording."""
    after = after or {}
    actor = ctx.actor or "El sistema"
    subject = ctx.subject or "un cliente"
    self_done = ctx.actor_id is not None and ctx.actor_id == ctx.subject_id
    klass = ctx.class_name or "una clase"
    when = f" · {short_when(ctx.starts_at, ctx.timezone)}" if ctx.starts_at else ""
    thing = ctx.object_name or after.get("name") or ""

    if action == "booking.confirmed":
        if after.get("source") == "waitlist":
            return f"{subject} tomó el cupo que se le ofreció en {klass}{when}"
        if self_done:
            return f"{subject} reservó {klass}{when}"
        return f"{actor} reservó {klass}{when} para {subject}"
    if action == "booking.cancelled":
        late = after.get("status") == "cancelled_late"
        detail = " (tarde, sin devolver el crédito)" if late else " (crédito devuelto)"
        if not after.get("credit_refunded") and not late:
            detail = " (el crédito ya había vencido)"
        if self_done:
            return f"{subject} canceló su reserva de {klass}{when}{detail}"
        return f"{actor} canceló la reserva de {subject} en {klass}{when}{detail}"
    if action == "attendance.marked":
        status = {"attended": "asistió", "no_show": "no asistió"}.get(str(after.get("status")), "sin marcar")
        return f"{actor} marcó que {subject} {status} a {klass}{when}"
    if action == "waitlist.joined":
        position = f" (puesto {after['position']})" if after.get("position") else ""
        return f"{subject} se unió a la lista de espera de {klass}{when}{position}"
    if action == "session.cancelled":
        n = int(after.get("bookings_cancelled") or 0)
        return (
            f"{actor} canceló la clase {klass}{when} ({n} {'reserva cancelada' if n == 1 else 'reservas canceladas'})"
        )
    if action == "session.updated":
        return f"{actor} modificó la clase {klass}{when}{_changed(before, after)}"
    if action == "schedule.generated":
        n = int(after.get("created") or 0)
        return f"{actor} publicó {n} {'clase' if n == 1 else 'clases'} del horario"
    if action.startswith("template."):
        slot = ""
        weekday = after.get("weekday", (before or {}).get("weekday"))
        start = after.get("start_time", (before or {}).get("start_time"))
        if weekday is not None and start:
            slot = f" de los {_WEEKDAYS[int(weekday)]} a las {_clock(start)}"
        name = ctx.object_name or "una clase"
        verb = {"template.created": "agregó", "template.deactivated": "pausó"}.get(action, "modificó")
        tail = _changed(before, after) if action == "template.updated" else ""
        return f"{actor} {verb} el horario de {name}{slot}{tail}"
    if action.startswith("class_type."):
        verb = {"class_type.created": "creó", "class_type.deactivated": "desactivó"}.get(action, "modificó")
        tail = _changed(before, after) if action == "class_type.updated" else ""
        return f"{actor} {verb} el tipo de clase {thing}{tail}".rstrip()
    if action.startswith("package."):
        verb = {"package.created": "creó", "package.deactivated": "retiró de la venta"}.get(action, "modificó")
        tail = _changed(before, after) if action == "package.updated" else ""
        return f"{actor} {verb} el paquete {thing}{tail}".rstrip()
    if action == "purchase.created":
        price = format_cop(int(after.get("amount_cop") or 0))
        method = _METHODS.get(str(after.get("method")), str(after.get("method") or ""))
        return f"{actor} vendió el paquete {after.get('package', '')} a {subject} por {price} ({method})"
    if action == "client.registered":
        return f"{subject} creó su cuenta en el estudio"
    if action == "client.created":
        return f"{actor} registró a {subject} desde la recepción"
    if action == "coach.created":
        return f"{actor} agregó a {subject} al equipo"
    if action == "coach.updated":
        if after.get("active") is False:
            return f"{actor} desactivó a {subject}"
        return f"{actor} modificó los datos de {subject}{_changed(before, after)}"
    if action == "member.password_reset":
        return f"{actor} restableció la contraseña de {subject}"
    if action == "auth.password_changed":
        return f"{actor} cambió su contraseña"
    if action == "auth.refresh_reuse_detected":
        return f"Se cerraron las sesiones de {ctx.actor or subject} porque un acceso se usó dos veces"
    if action == "studio.created":
        return f"{actor} creó el estudio {after.get('name', '')}".rstrip()
    if action == "studio.updated":
        return f"{actor} cambió los ajustes del estudio{_changed(before, after)}"
    return f"{actor}: {action}"
