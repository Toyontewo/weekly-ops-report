"""Delivery: archive to disk, then email and/or Slack if configured.
Each channel is optional and switched on by its environment variables."""

import csv
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

from .http import request_json


def archive(md, html_doc, out_dir, day):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{day.strftime('%d-%m-%Y')}-weekly-ops-report"
    md_path, html_path = out_dir / f"{stem}.md", out_dir / f"{stem}.html"
    md_path.write_text(md)
    html_path.write_text(html_doc)
    return md_path, html_path


def email(subject, md, html_doc):
    user, password, to = (os.environ.get(k) for k in ("SMTP_USER", "SMTP_APP_PASSWORD", "REPORT_TO"))
    if not (user and password and to):
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(md)
    msg.add_alternative(html_doc, subtype="html")
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    return True


def slack(subject, summary_lines):
    url = os.environ.get("SLACK_WEBHOOK_URL")
    if not url:
        return False
    text = f"*{subject}*\n" + "\n".join(f"• {line}" for line in summary_lines)
    request_json("POST", url, body={"text": text})
    return True


def log_run(path, row):
    path = Path(path)
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def time_saved(path, manual_minutes):
    """Successful live runs x your measured manual time per report."""
    path = Path(path)
    if not manual_minutes or not path.exists():
        return None, 0
    with path.open() as f:
        runs = sum(1 for r in csv.DictReader(f) if r.get("status") == "ok" and r.get("mode") == "live")
    return round(runs * manual_minutes / 60, 1), runs
