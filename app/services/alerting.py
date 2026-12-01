import os
import requests


def send_alert_webhook(service_name: str, message: str, ai_analysis: dict):
    """Sends an incident notification webhook (Discord / Slack / generic) if configured."""
    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return

    severity = ai_analysis.get("severity", "UNKNOWN")
    root_cause = ai_analysis.get("root_cause", "N/A")
    fix = ai_analysis.get("suggested_fix", "N/A")
    component = ai_analysis.get("affected_component", service_name)

    if "hooks.slack.com" in webhook_url:
        payload = {
            "text": f"*[{severity}] Incident in `{service_name}`* ({component})\n*Error:* `{message[:250]}`\n*Root Cause:* {root_cause}\n*Suggested Fix:* {fix}"
        }
    else:
        payload = {
            "content": f"🚨 **[{severity}] Incident Detected in `{service_name}`**",
            "embeds": [
                {
                    "title": f"RCA: {service_name} ({component})",
                    "color": 15158332 if severity == "CRITICAL" else 15105570,
                    "fields": [
                        {"name": "Error", "value": f"`{message[:250]}`", "inline": False},
                        {"name": "Root Cause", "value": root_cause, "inline": False},
                        {"name": "Suggested Fix", "value": fix, "inline": False},
                    ],
                }
            ],
        }

    try:
        requests.post(webhook_url, json=payload, timeout=3)
    except Exception as exc:
        print(f"⚠️ [WEBHOOK FAILED]: {exc}")
