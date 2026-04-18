"""
Email and Slack notifications for completed/failed scans.
"""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import httpx

from config import settings


def _build_html_email(site_url: str, scan_id: str, summary: dict) -> str:
    score = summary.get("overall_score", 0)
    critical = summary.get("critical", 0)
    warning = summary.get("warning", 0)
    total = summary.get("total_issues", 0)
    headline = summary.get("headline", "")
    color = "#22c55e" if score >= 80 else "#f59e0b" if score >= 50 else "#ef4444"

    return f"""
<!DOCTYPE html>
<html>
<body style="font-family: sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; color: #1e293b;">
  <div style="background: #0f172a; padding: 24px; border-radius: 12px; text-align: center;">
    <h1 style="color: white; margin: 0; font-size: 22px;">Web Audit Report</h1>
    <p style="color: #94a3b8; margin: 8px 0 0;">{site_url}</p>
  </div>

  <div style="margin: 24px 0; text-align: center;">
    <div style="display: inline-block; background: {color}; color: white;
                font-size: 48px; font-weight: bold; width: 100px; height: 100px;
                line-height: 100px; border-radius: 50%;">
      {score}
    </div>
    <p style="color: #64748b; margin-top: 8px;">Overall Score</p>
  </div>

  <div style="display: flex; gap: 12px; margin: 20px 0;">
    <div style="flex: 1; background: #fee2e2; border-radius: 8px; padding: 16px; text-align: center;">
      <div style="font-size: 28px; font-weight: bold; color: #dc2626;">{critical}</div>
      <div style="color: #7f1d1d; font-size: 14px;">Critical</div>
    </div>
    <div style="flex: 1; background: #fef3c7; border-radius: 8px; padding: 16px; text-align: center;">
      <div style="font-size: 28px; font-weight: bold; color: #d97706;">{warning}</div>
      <div style="color: #78350f; font-size: 14px;">Warnings</div>
    </div>
    <div style="flex: 1; background: #f1f5f9; border-radius: 8px; padding: 16px; text-align: center;">
      <div style="font-size: 28px; font-weight: bold; color: #475569;">{total}</div>
      <div style="color: #475569; font-size: 14px;">Total Issues</div>
    </div>
  </div>

  <p style="color: #374151;">{headline}</p>

  <a href="http://localhost:3001/scans/{scan_id}"
     style="display: inline-block; background: #3b82f6; color: white; padding: 12px 24px;
            border-radius: 8px; text-decoration: none; font-weight: bold; margin-top: 16px;">
    View Full Report
  </a>

  <p style="color: #94a3b8; font-size: 12px; margin-top: 32px;">
    Sent by Web Audit Agent
  </p>
</body>
</html>"""


def send_email_notification(to_email: str, site_url: str, scan_id: str, summary: dict) -> bool:
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"Web Audit Complete: {site_url} — Score {summary.get('overall_score', 0)}/100"
        msg["From"] = settings.NOTIFICATION_FROM_EMAIL
        msg["To"] = to_email

        html_body = _build_html_email(site_url, scan_id, summary)
        text_body = (
            f"Web Audit Report for {site_url}\n"
            f"Score: {summary.get('overall_score', 0)}/100\n"
            f"Critical: {summary.get('critical', 0)} | Warnings: {summary.get('warning', 0)} | Total: {summary.get('total_issues', 0)}\n"
            f"\nView report: http://localhost:3001/scans/{scan_id}"
        )

        msg.attach(MIMEText(text_body, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.NOTIFICATION_FROM_EMAIL, to_email, msg.as_string())
        return True
    except Exception:
        return False


def send_slack_notification(webhook_url: str, site_url: str, scan_id: str, summary: dict) -> bool:
    if not webhook_url:
        return False
    score = summary.get("overall_score", 0)
    critical = summary.get("critical", 0)
    warning = summary.get("warning", 0)
    total = summary.get("total_issues", 0)
    emoji = "✅" if score >= 80 else "⚠️" if score >= 50 else "🚨"
    color = "good" if score >= 80 else "warning" if score >= 50 else "danger"

    payload = {
        "text": f"{emoji} Web Audit Complete: *{site_url}*",
        "attachments": [
            {
                "color": color,
                "fields": [
                    {"title": "Score", "value": f"{score}/100", "short": True},
                    {"title": "Critical Issues", "value": str(critical), "short": True},
                    {"title": "Warnings", "value": str(warning), "short": True},
                    {"title": "Total Issues", "value": str(total), "short": True},
                    {
                        "title": "Summary",
                        "value": summary.get("headline", ""),
                        "short": False,
                    },
                    {
                        "title": "View Report",
                        "value": f"<http://localhost:3001/scans/{scan_id}|Open Dashboard>",
                        "short": False,
                    },
                ],
            }
        ],
    }
    try:
        resp = httpx.post(webhook_url, json=payload, timeout=10)
        return resp.status_code == 200
    except Exception:
        return False
