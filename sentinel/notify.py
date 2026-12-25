"""notify.py: tell a human when something happened.

send_alert(message) always prints the message with a timestamp and appends it to alerts.log.
If TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set, it also sends it to Telegram.
With no token it simply works in log-only mode, so Sentinel runs fine without Telegram.

Set the two values in a .env file (copy .env.example). .env is git-ignored:
NEVER write the token in code or commit it.
"""

import os
from datetime import datetime
from pathlib import Path

import requests

TELEGRAM_URL = "https://api.telegram.org/bot{token}/sendMessage"


def load_env_file(path=".env"):
    """Read KEY=VALUE lines from a .env file into os.environ.

    Values already set in the real environment win. A missing file is fine.
    (python-dotenv does this too; this is the 10-line version, so no extra dependency.)
    """
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def send_telegram(message, token, chat_id, timeout=5):
    """POST the message to the Telegram Bot API. Return True if Telegram accepted it.

    Never raises: no internet must not crash Sentinel.
    """
    try:
        response = requests.post(
            TELEGRAM_URL.format(token=token),
            data={"chat_id": chat_id, "text": message},
            timeout=timeout,
        )
        return response.status_code == 200
    except requests.exceptions.RequestException:
        # Don't print the error itself: its text can contain the URL, and the URL contains the token.
        return False


def send_alert(message, log_path="alerts.log"):
    """Print the alert, append it to log_path, and send it to Telegram if configured.

    Returns how it went out: "telegram", "telegram failed (logged only)" or "log only".
    """
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    if token and chat_id:
        channel = "telegram" if send_telegram(message, token, chat_id) else "telegram failed (logged only)"
    else:
        channel = "log only"

    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  ALERT [{channel}]  {message}"
    print(line, flush=True)
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as file:
        file.write(line + "\n")
    return channel
