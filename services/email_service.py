"""
services/email_service.py
----------------------------
Milestone 4, Part 1 -- SMTP-based professional doctor account
provisioning. The Admin is the only role that can create a doctor
account (authentication/auth_service.py:create_doctor_account); this
module is the one new piece of Milestone 4 wired in right after that
call succeeds -- it emails the doctor's login credentials to the
official email address the admin typed into the Create Doctor form.

Design notes (see README "Milestone 4 Setup -- SMTP" for the full
walkthrough):
  - Plain smtplib + email.message.EmailMessage, TLS on port 587,
    talking to Gmail's SMTP relay (smtp.gmail.com) by default -- no new
    third-party dependency, matches the brief exactly.
  - Credentials (SMTP_USERNAME/SMTP_PASSWORD, i.e. a Gmail address +
    App Password) come ONLY from environment variables via
    config.settings.SMTP_CONFIG -- never hard-coded, never logged, and
    never shown in the UI.
  - Every function returns an (ok, message) tuple and NEVER raises --
    an SMTP hiccup must not crash doctor creation, which already
    succeeded in MySQL by the time this runs. The caller (Admin
    dashboard) shows the two outcomes -- "account created" and "email
    sent" -- as two separate, clearly labelled results, per the brief's
    "do NOT silently fail" requirement.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from config.settings import SMTP_CONFIG

logger = logging.getLogger(__name__)


def is_email_configured() -> bool:
    return SMTP_CONFIG.is_configured


def _doctor_credentials_html(doctor_name: str, username: str, temporary_password: str, login_url: str) -> str:
    """Professional HTML email body -- IPCMS+ branding, a clear
    credentials block, a login button, and a security/no-reply notice,
    per the brief's "Email Content" section."""
    return f"""\
<div style="font-family:Segoe UI,Arial,sans-serif;background:#f4f6fb;padding:32px 0;">
  <div style="max-width:520px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;
              box-shadow:0 4px 18px rgba(30,41,59,0.08);">
    <div style="background:linear-gradient(135deg,#2563eb,#7c3aed);padding:26px 32px;">
      <div style="color:#ffffff;font-size:22px;font-weight:700;">IPCMS<span style="color:#c7d2fe;">+</span></div>
      <div style="color:#e0e7ff;font-size:12px;margin-top:2px;">Integrated Patient Care Management System</div>
    </div>
    <div style="padding:28px 32px;">
      <p style="font-size:15px;color:#1e293b;">Dear Dr. {doctor_name},</p>
      <p style="font-size:14px;color:#334155;line-height:1.6;">
        Your IPCMS+ doctor account has been created successfully by the hospital administrator.
      </p>
      <div style="background:#f1f5f9;border-radius:10px;padding:16px 20px;margin:20px 0;">
        <div style="font-size:12px;color:#64748b;text-transform:uppercase;letter-spacing:0.04em;margin-bottom:8px;">
          Account Details
        </div>
        <div style="font-size:14px;color:#1e293b;margin-bottom:6px;"><b>Login Email:</b> {username}</div>
        <div style="font-size:14px;color:#1e293b;"><b>Temporary Password:</b> {temporary_password}</div>
      </div>
      <div style="text-align:center;margin:26px 0;">
        <a href="{login_url}" style="background:#2563eb;color:#ffffff;text-decoration:none;padding:11px 26px;
           border-radius:8px;font-size:14px;font-weight:600;display:inline-block;">Log in to IPCMS+</a>
      </div>
      <p style="font-size:13px;color:#475569;line-height:1.6;">
        Please log in using the credentials above and <b>change your password immediately</b> after your
        first login.
      </p>
      <hr style="border:none;border-top:1px solid #e2e8f0;margin:22px 0;" />
      <p style="font-size:12px;color:#94a3b8;line-height:1.6;">
        🔒 This is an automated, no-reply message from IPCMS+. Please do not reply to this email.
        If you were not expecting this account, contact your hospital administrator.
      </p>
      <p style="font-size:13px;color:#64748b;margin-top:18px;">
        Regards,<br/>IPCMS+ Administration<br/>
        <span style="color:#94a3b8;">Integrated Patient Care Management System</span>
      </p>
    </div>
  </div>
</div>
"""


def _doctor_credentials_text(doctor_name: str, username: str, temporary_password: str, login_url: str) -> str:
    return (
        f"Dear Dr. {doctor_name},\n\n"
        f"Your IPCMS+ doctor account has been created successfully by the hospital administrator.\n\n"
        f"Account Details:\n"
        f"Login Email: {username}\n"
        f"Temporary Password: {temporary_password}\n\n"
        f"Login URL:\n{login_url}\n\n"
        f"Please log in using these credentials and change your password after your first login.\n\n"
        f"This is an automated message from IPCMS+. Please do not reply to this email.\n\n"
        f"Regards,\nIPCMS+ Administration\nIntegrated Patient Care Management System\n"
    )


def send_doctor_credentials_email(
    doctor_name: str,
    to_email: str,
    username: str,
    temporary_password: str,
) -> tuple[bool, str]:
    """Sends the welcome/credentials email to a newly created doctor's
    official email address. Returns (ok, friendly_message); never
    raises. Called by dashboard/admin.py right after
    create_doctor_account() succeeds -- account creation in MySQL has
    ALREADY happened by this point regardless of the outcome here."""
    if not SMTP_CONFIG.is_configured:
        return False, (
            "Email could not be sent: SMTP isn't configured yet. Add SMTP_HOST, SMTP_PORT, "
            "SMTP_USERNAME and SMTP_PASSWORD to your .env file -- see README \"Milestone 4 Setup -- SMTP\"."
        )

    if not to_email or "@" not in to_email:
        return False, "Email could not be sent: the doctor's official email address looks invalid."

    msg = EmailMessage()
    msg["Subject"] = "Welcome to IPCMS+ — Doctor Account Credentials"
    msg["From"] = f"{SMTP_CONFIG.from_name} <{SMTP_CONFIG.username}>"
    msg["To"] = to_email
    msg["Reply-To"] = SMTP_CONFIG.username  # still no-reply in spirit; avoids replies bouncing/erroring
    msg.set_content(_doctor_credentials_text(doctor_name, username, temporary_password, SMTP_CONFIG.app_login_url))
    msg.add_alternative(
        _doctor_credentials_html(doctor_name, username, temporary_password, SMTP_CONFIG.app_login_url),
        subtype="html",
    )

    try:
        with smtplib.SMTP(SMTP_CONFIG.host, SMTP_CONFIG.port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(SMTP_CONFIG.username, SMTP_CONFIG.password)
            server.send_message(msg)
        return True, f"Credentials email sent to {to_email}."
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed for %s", SMTP_CONFIG.username)
        return False, (
            "Email could not be sent: SMTP login was rejected. Double-check SMTP_USERNAME and that "
            "SMTP_PASSWORD is a Gmail App Password (not your normal Gmail password) -- see README "
            "\"Milestone 4 Setup -- SMTP\"."
        )
    except (smtplib.SMTPException, OSError, TimeoutError) as exc:
        logger.exception("SMTP send failed")
        return False, f"Email could not be sent. Please verify SMTP configuration. (Details: {exc})"
    except Exception as exc:  # pragma: no cover - never let email failure bubble up as a crash
        logger.exception("Unexpected error sending doctor credentials email")
        return False, f"Email could not be sent due to an unexpected error. (Details: {exc})"
