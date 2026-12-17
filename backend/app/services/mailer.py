"""Outgoing email (password reset). Uses plain SMTP so any provider works: Gmail (with an app password),
Outlook, Brevo, Resend's SMTP, etc. Configure SMTP_* in backend/.env; without it, no email is sent."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from ..config import get_settings

log = logging.getLogger("modguard.mail")


def email_enabled() -> bool:
    s = get_settings()
    return bool(s.smtp_host and s.smtp_from)


def send_email(to: str, subject: str, text: str) -> bool:
    """Returns True when the message was handed to the SMTP server. Never raises."""
    s = get_settings()
    if not email_enabled():
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(text)
    try:
        if s.smtp_port == 465:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ssl.create_default_context(), timeout=20) as smtp:
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                smtp.ehlo()
                if smtp.has_extn("starttls"):
                    smtp.starttls(context=ssl.create_default_context())
                    smtp.ehlo()
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        return True
    except Exception as e:  # noqa: BLE001 — a mail failure must not reveal anything to the requester
        log.warning("Could not send email to %s: %r", to, e)
        return False
