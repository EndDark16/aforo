"""Email delivery backends: Resend (HTTP), SMTP (Mailpit locally) or store-only."""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage
from typing import Protocol

import httpx

from app.core.config import Settings
from app.modules.notifications.domain import RenderedEmail


class EmailSender(Protocol):
    async def send(self, to: str, email: RenderedEmail) -> None: ...


class StoreOnlySender:
    """Production default: messages live only in the in-app demo inbox."""

    async def send(self, to: str, email: RenderedEmail) -> None:
        return None


class ResendSender:
    def __init__(self, api_key: str, sender: str, client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._sender = sender
        self._client = client

    async def send(self, to: str, email: RenderedEmail) -> None:
        payload = {
            "from": self._sender,
            "to": [to],
            "subject": email.subject,
            "text": email.body_text,
            "html": email.body_html,
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        if self._client is not None:
            response = await self._client.post("https://api.resend.com/emails", json=payload, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post("https://api.resend.com/emails", json=payload, headers=headers)
        response.raise_for_status()


class SmtpSender:
    def __init__(self, host: str, port: int, sender: str) -> None:
        self._host = host
        self._port = port
        self._sender = sender

    def _send_sync(self, to: str, email: RenderedEmail) -> None:
        msg = EmailMessage()
        msg["From"] = self._sender
        msg["To"] = to
        msg["Subject"] = email.subject
        msg.set_content(email.body_text)
        msg.add_alternative(email.body_html, subtype="html")
        with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
            smtp.send_message(msg)

    async def send(self, to: str, email: RenderedEmail) -> None:
        await asyncio.to_thread(self._send_sync, to, email)


def sender_from_settings(settings: Settings) -> EmailSender:
    if settings.resend_api_key:
        return ResendSender(settings.resend_api_key, settings.email_from)
    if settings.smtp_host:
        return SmtpSender(settings.smtp_host, settings.smtp_port, settings.email_from)
    return StoreOnlySender()
