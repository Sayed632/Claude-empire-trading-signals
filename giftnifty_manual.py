"""
giftnifty_manual.py
=====================
Since GIFT Nifty can't be reliably scraped for free (loads via JavaScript
on every consumer site), this script asks YOU instead. It sends a Telegram
message with three tappable buttons (Bullish / Bearish / Flat), waits for
your tap, and saves the result to giftnifty_cache.json so macro_data.py
can use it instead of guessing.

Usage (Colab):
    Store TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in Colab Secrets first.
    python giftnifty_manual.py

Run this each morning around 9:00 AM before the market opens.
"""

import json
import time
import requests
from datetime import datetime

try:
    from google.colab import userdata
    BOT_TOKEN = userdata.get("TELEGRAM_BOT_TOKEN")
    CHAT_ID = userdata.get("TELEGRAM_CHAT_ID")
except Exception:
    import os
    BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
    CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

CACHE_FILE = "giftnifty_cache.json"
POLL_TIMEOUT_SECONDS = 300  # wait up to 5 minutes for your tap
POLL_INTERVAL_SECONDS = 5


def send_prompt():
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    keyboard = {
        "inline_keyboard": [[
            {"text": "📈 Bullish", "callback_data": "BULLISH"},
            {"text": "📉 Bearish", "callback_data": "BEARISH"},
            {"text": "➖ Flat", "callback_data": "FLAT"},
        ]]
    }
    payload = {
        "chat_id": CHAT_ID,
        "text": "What's GIFT Nifty showing right now?",
        "reply_markup": json.dumps(keyboard),
    }
    resp = requests.post(url, data=payload, timeout=10)
    resp.raise_for_status()
    message_id = resp.json()["result"]["message_id"]
    print("Prompt sent to Telegram. Waiting for your tap...")
    return message_id


def get_latest_offset():
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    resp = requests.get(url, params={"limit": 1, "offset": -1}, timeout=10)
    resp.raise_for_status()
    results = resp.json().get("result", [])
    if results:
        return results[-1]["update_id"]
    return 0


def poll_for_reply(after_offset, sent_message_id):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    elapsed = 0
    while elapsed < POLL_TIMEOUT_SECONDS:
        resp = requests.get(
            url,
            params={"offset": after_offset + 1, "timeout": POLL_INTERVAL_SECONDS},
            timeout=POLL_INTERVAL_SECONDS + 10,
        )
        resp.raise_for_status()
        updates = resp.json().get("result", [])

        for update in updates:
            after_offset = update["update_id"]
            callback = update.get("callback_query")
            if callback and callback["message"]["message_id"] == sent_message_id:
                choice = callback["data"]
                # Acknowledge the tap so Telegram stops showing the loading spinner
                ack_url = f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery"
                requests.post(ack_url, data={
                    "callback_query_id": callback["id"],
                    "text": f"Got it: {choice}",
                }, timeout=10)
                return choice

        elapsed += POLL_INTERVAL_SECONDS
        print(f"Still waiting... ({elapsed}s / {POLL_TIMEOUT_SECONDS}s)")

    return None


def save_cache(bias):
    data = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M:%S"),
        "bias": bias,
    }
    with open(CACHE_FILE, "w") as f:
        json.dump(data, f)
    print(f"Saved: {data}")


def main():
    if not BOT_TOKEN or not CHAT_ID:
        print("ERROR: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not found.")
        print("Add them in Colab Secrets (key icon on the left sidebar).")
        return

    last_offset = get_latest_offset()
    message_id = send_prompt()
    choice = poll_for_reply(last_offset, message_id)

    if choice:
        save_cache(choice)
        print(f"GIFT Nifty bias recorded as: {choice}")
    else:
        print("No reply received within timeout. Cache not updated.")
        print("macro_data.py will fall back to UNKNOWN for today.")


if __name__ == "__main__":
    main()
