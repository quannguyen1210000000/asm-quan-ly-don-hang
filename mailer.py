# mailer.py - Gửi email thật qua Google Apps Script (HTTPS), Brevo API hoặc Gmail SMTP
import json, os, smtplib, urllib.request
from email.mime.text import MIMEText
from pathlib import Path
from typing import Tuple
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def send_real_email(to_email: str, subject: str, body: str) -> Tuple[bool, str]:
    """
    Trả về (True, 'Đã gửi thật') nếu gửi thành công,
    hoặc (False, lý do) nếu chưa cấu hình / lỗi gửi.
    """
    webhook_url = os.getenv("MAIL_WEBHOOK_URL", "").strip()
    brevo_key = os.getenv("BREVO_API_KEY", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()

    # Cách 1 (Khuyên dùng trên Render Free): Google Apps Script Web App qua HTTPS
    if webhook_url:
        try:
            payload = json.dumps({"to": to_email, "subject": subject, "body": body}).encode("utf-8")
            req = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                if 200 <= resp.status < 300:
                    return True, "Đã gửi email thật qua Gmail (Google Apps Script)"
                return False, f"Lỗi webhook HTTP {resp.status}"
        except Exception as e:
            return False, f"Lỗi gửi qua Google Apps Script: {e}"

    # Cách 2 (Chạy tốt trên Render Free): Brevo API qua HTTPS
    if brevo_key:
        try:
            sender = os.getenv("MAIL_FROM", smtp_user or "no-reply@orderai.vn").strip()
            payload = json.dumps({
                "sender": {"name": "Order Management", "email": sender},
                "to": [{"email": to_email}],
                "subject": subject,
                "textContent": body,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.brevo.com/v3/smtp/email",
                data=payload,
                headers={"Content-Type": "application/json", "api-key": brevo_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                if 200 <= resp.status < 300:
                    return True, "Đã gửi email thật qua Brevo"
                return False, f"Lỗi Brevo HTTP {resp.status}"
        except Exception as e:
            return False, f"Lỗi gửi qua Brevo: {e}"

    # Cách 3 (Chạy tốt trên máy Local): Gmail SMTP
    if smtp_user and smtp_pass:
        try:
            msg = MIMEText(body, "plain", "utf-8")
            msg["Subject"] = subject
            msg["From"] = smtp_user
            msg["To"] = to_email
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, [to_email], msg.as_string())
            return True, "Đã gửi email thật qua Gmail SMTP"
        except Exception as e:
            return False, f"Lỗi gửi SMTP: {e}"

    return False, "Chưa cấu hình MAIL_WEBHOOK_URL (đang lưu chế độ mẫu)"
