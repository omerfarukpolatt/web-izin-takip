import os
import smtplib
from email.message import EmailMessage


def is_mail_configured() -> bool:
    return bool(
        os.getenv("SMTP_HOST")
        and os.getenv("SMTP_PORT")
        and os.getenv("SMTP_USERNAME")
        and os.getenv("SMTP_PASSWORD")
    )


def send_mail(to_email: str, subject: str, body: str) -> bool:
    if not to_email or not is_mail_configured():
        return False

    smtp_host = os.getenv("SMTP_HOST").strip()
    smtp_port = int(os.getenv("SMTP_PORT").strip())
    smtp_user = os.getenv("SMTP_USERNAME").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD").strip()
    from_email = (os.getenv("SMTP_FROM") or smtp_user).strip()
    use_tls = os.getenv("SMTP_USE_TLS", "1").strip() == "1"

    msg = EmailMessage()
    msg["From"] = from_email
    msg["To"] = to_email.strip()
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            if use_tls:
                server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception:
        return False


def notify_admin_new_leave_request(
    employee_name: str,
    start_date_str: str,
    end_date_str: str,
    applicable_days: int,
    note: str = "",
):
    admin_email = (os.getenv("ADMIN_NOTIFY_EMAIL") or "").strip()
    if not admin_email:
        return

    subject = f"Yeni İzin Talebi: {employee_name} ({start_date_str} - {end_date_str})"
    body = (
        f"Merhaba,\n\n"
        f"{employee_name} adlı personel yeni bir izin talebi oluşturdu:\n"
        f"- Tarih Aralığı: {start_date_str} - {end_date_str}\n"
        f"- Düşülecek İş Günü: {applicable_days} gün\n"
        f"- Not: {note or '-'}\n\n"
        f"Talebi incelemek için yönetim paneline giriş yapabilirsin."
    )
    send_mail(admin_email, subject, body)


def notify_employee_request_decision(
    employee_email: str | None,
    employee_name: str,
    start_date_str: str,
    end_date_str: str,
    approved: bool,
    added_days: int = 0,
    admin_note: str = "",
):
    if not employee_email:
        return

    status_label = "Onaylandı" if approved else "Reddedildi"
    subject = f"İzin Talebiniz {status_label}: {start_date_str} - {end_date_str}"

    if approved:
        detail_line = f"- İşlenen İzin Günü: {added_days} gün\n"
    else:
        detail_line = "- Bakiye Düşümü: Yapılmadı\n"

    body = (
        f"Merhaba {employee_name},\n\n"
        f"{start_date_str} - {end_date_str} tarihleri arasındaki izin talebin {status_label.lower()}.\n"
        f"{detail_line}"
        f"- Yönetici Notu: {admin_note or '-'}\n"
    )
    send_mail(employee_email, subject, body)
