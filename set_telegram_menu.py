#!/usr/bin/env python3
"""Configure the permanent Telegram Mini App menu button on the Telegram bot (NewLife)."""

from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python3 set_telegram_menu.py <HTTPS_APP_URL>")
        return 1

    app_url = sys.argv[1].strip()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("Error: TELEGRAM_BOT_TOKEN is not set", file=sys.stderr)
        return 1

    payload = json.dumps({
        "menu_button": {
            "type": "web_app",
            "text": "📊 Offres",
            "web_app": {"url": app_url},
        }
    }).encode("utf-8")

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/setChatMenuButton",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        print("setChatMenuButton:", res)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
