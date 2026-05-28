"""Email delivery service.

Primary:  SMTP  (works locally, configure via .env SMTP_* vars)
Optional: Amazon SES (set USE_SES=true in .env)
"""
from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Union

from app.core.config import settings
from app.core.metrics import EMAILS_SENT

logger = logging.getLogger(__name__)


# ── Internal helpers ──────────────────────────────────────────────────────────

def _build_message(
    to_addresses: List[str],
    subject: str,
    body_html: str,
    body_text: str = "",
) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.NOTIFICATION_FROM_NAME} <{settings.NOTIFICATION_FROM_EMAIL}>"
    msg["To"] = ", ".join(to_addresses)
    if body_text:
        msg.attach(MIMEText(body_text, "plain", "utf-8"))
    msg.attach(MIMEText(body_html, "html", "utf-8"))
    return msg


def _notification_html(title: str, body: str, cta_url: str = "", cta_label: str = "") -> str:
    cta_block = ""
    if cta_url:
        cta_block = f"""
        <div style="margin-top:24px">
          <a href="{cta_url}"
             style="background:#252064;color:#fff;text-decoration:none;
                    padding:12px 24px;border-radius:8px;font-size:14px;font-weight:600">
            {cta_label or "Open QuizerAI"}
          </a>
        </div>"""
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head><meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/></head>
    <body style="margin:0;padding:0;background:#f3f4f6;font-family:'Helvetica Neue',Arial,sans-serif">
      <table role="presentation" cellpadding="0" cellspacing="0"
             style="width:100%;max-width:600px;margin:40px auto;background:#fff;
                    border-radius:16px;box-shadow:0 4px 24px rgba(0,0,0,.08);overflow:hidden">
        <!-- Header -->
        <tr>
          <td style="background:linear-gradient(135deg,#252064,#2cc2ca);padding:32px 40px;text-align:center">
            <h1 style="color:#fff;font-size:22px;font-weight:700;margin:0">QuizerAI</h1>
          </td>
        </tr>
        <!-- Body -->
        <tr>
          <td style="padding:36px 40px">
            <h2 style="color:#1a1a2e;font-size:20px;font-weight:600;margin:0 0 16px">{title}</h2>
            <p style="color:#444;font-size:15px;line-height:1.7;margin:0">{body}</p>
            {cta_block}
          </td>
        </tr>
        <!-- Footer -->
        <tr>
          <td style="background:#f9f9fb;padding:20px 40px;border-top:1px solid #eee;text-align:center">
            <p style="color:#9ca3af;font-size:12px;margin:0">
              &copy; QuizerAI Platform · This is an automated message. Please do not reply.
            </p>
          </td>
        </tr>
      </table>
    </body>
    </html>"""


# ── Delivery functions ─────────────────────────────────────────────────────────

def send_email_smtp(
    to_addresses: List[str],
    subject: str,
    body_html: str,
    body_text: str = "",
) -> bool:
    if not settings.SMTP_USER:
        logger.warning("[EMAIL] SMTP_USER not configured — skipping send to %s", to_addresses)
        return False
    try:
        msg = _build_message(to_addresses, subject, body_html, body_text)
        if settings.SMTP_SSL:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT)
        with server:
            if settings.SMTP_TLS and not settings.SMTP_SSL:
                server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(
                settings.NOTIFICATION_FROM_EMAIL,
                to_addresses,
                msg.as_string(),
            )
        logger.info("[EMAIL:SMTP] Sent '%s' to %s", subject, to_addresses)
        EMAILS_SENT.labels(provider="smtp", status="success").inc()
        return True
    except Exception as exc:
        logger.error("[EMAIL:SMTP] Error sending to %s: %s", to_addresses, exc)
        EMAILS_SENT.labels(provider="smtp", status="failure").inc()
        return False


def send_email_ses(
    to_addresses: List[str],
    subject: str,
    body_html: str,
    body_text: str = "",
) -> bool:
    """Send via Amazon SES using its SMTP endpoint (TLS on port 587).

    Credentials are the SES-specific SMTP credentials obtained from
    AWS Console → SES → SMTP Settings → "Create SMTP credentials".
    These are NOT the raw IAM secret key — they are a derived password.
    """
    if not settings.SES_SMTP_USERNAME:
        logger.warning("[EMAIL:SES] SES_SMTP_USERNAME not configured — skipping send to %s", to_addresses)
        return False
    try:
        msg = _build_message(to_addresses, subject, body_html, body_text)
        with smtplib.SMTP(settings.SES_SMTP_HOST, settings.SES_SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.SES_SMTP_USERNAME, settings.SES_SMTP_PASSWORD)
            server.sendmail(
                settings.NOTIFICATION_FROM_EMAIL,
                to_addresses,
                msg.as_string(),
            )
        logger.info("[EMAIL:SES] Sent '%s' to %s", subject, to_addresses)
        EMAILS_SENT.labels(provider="ses", status="success").inc()
        return True
    except Exception as exc:
        logger.error("[EMAIL:SES] Error sending to %s: %s", to_addresses, exc)
        EMAILS_SENT.labels(provider="ses", status="failure").inc()
        return False


def send_email(
    to_addresses: Union[List[str], str],
    subject: str,
    body_html: str,
    body_text: str = "",
) -> bool:
    """Route to SES or SMTP depending on configuration."""
    if isinstance(to_addresses, str):
        to_addresses = [to_addresses]
    if not to_addresses:
        return False
    if settings.USE_SES:
        return send_email_ses(to_addresses, subject, body_html, body_text)
    return send_email_smtp(to_addresses, subject, body_html, body_text)


# ── Pre-built notification email helpers ──────────────────────────────────────

def send_notification_email(
    to_email: str,
    title: str,
    body: str,
    cta_url: str = "",
    cta_label: str = "",
) -> bool:
    html = _notification_html(title, body, cta_url, cta_label)
    return send_email(to_email, title, html, body)
