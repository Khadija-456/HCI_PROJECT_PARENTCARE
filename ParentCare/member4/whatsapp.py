"""
whatsapp.py - thin wrapper around the WhatsApp Cloud API (Meta).

Nothing here runs unless you set these in your .env file:
    WHATSAPP_TOKEN=...             (access token from Meta developer dashboard)
    WHATSAPP_PHONE_NUMBER_ID=...   (the sender number id, NOT the phone number)
    WHATSAPP_VERIFY_TOKEN=...      (any secret word you choose; Meta sends it back to verify the webhook)
    WHATSAPP_APP_SECRET=...        (optional, enables signature checking of incoming webhooks)
    M4_DEFAULT_COUNTRY_CODE=92     (so 0300... becomes 92300...)

If it is not configured every function returns False/None and the project keeps
working through the in-app chat (the backup plan in the project document).

Good to know: on a test number Meta only lets you message numbers you have added
as 'recipients', and outside a 24-hour conversation window it only allows approved
TEMPLATE messages.  For the demo, message the bot first from the parent's phone.
"""
import logging
import os

import requests

from . import config  # noqa: F401  (importing it loads your .env file)
from .state import digits

log = logging.getLogger("member4.whatsapp")
GRAPH = "https://graph.facebook.com/v20.0"
TIMEOUT = 15


def _token():
    return os.environ.get("WHATSAPP_TOKEN", "")


def _phone_id():
    return os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")


def configured():
    return bool(_token() and _phone_id())


def normalize_phone(phone):
    """03007654321 -> 923007654321   (WhatsApp wants country code, digits only)"""
    d = digits(phone)
    cc = os.environ.get("M4_DEFAULT_COUNTRY_CODE", "92")
    if d.startswith("00"):
        d = d[2:]
    elif d.startswith("0"):
        d = cc + d[1:]
    return d


def _headers():
    return {"Authorization": f"Bearer {_token()}"}


def send_text(to_phone, text):
    if not configured() or not to_phone:
        return False
    try:
        r = requests.post(
            f"{GRAPH}/{_phone_id()}/messages",
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": normalize_phone(to_phone),
                  "type": "text", "text": {"body": text}},
            timeout=TIMEOUT,
        )
        if r.status_code >= 300:
            log.warning("WhatsApp send failed %s: %s", r.status_code, r.text[:200])
        return r.status_code < 300
    except requests.RequestException as e:
        log.warning("WhatsApp send error: %s", e)
        return False


def send_audio_file(to_phone, path):
    """Upload an mp3 and send it as a voice message."""
    if not configured() or not to_phone or not os.path.exists(path):
        return False
    try:
        with open(path, "rb") as f:
            up = requests.post(
                f"{GRAPH}/{_phone_id()}/media",
                headers=_headers(),
                data={"messaging_product": "whatsapp", "type": "audio/mpeg"},
                files={"file": (os.path.basename(path), f, "audio/mpeg")},
                timeout=30,
            )
        if up.status_code >= 300:
            return False
        media_id = up.json().get("id")
        r = requests.post(
            f"{GRAPH}/{_phone_id()}/messages",
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": normalize_phone(to_phone),
                  "type": "audio", "audio": {"id": media_id}},
            timeout=TIMEOUT,
        )
        return r.status_code < 300
    except (requests.RequestException, ValueError) as e:
        log.warning("WhatsApp audio error: %s", e)
        return False


def download_media(media_id):
    """Voice note from the parent -> raw bytes (None on failure)."""
    if not configured():
        return None
    try:
        meta = requests.get(f"{GRAPH}/{media_id}", headers=_headers(), timeout=TIMEOUT)
        meta.raise_for_status()
        blob = requests.get(meta.json()["url"], headers=_headers(), timeout=30)
        blob.raise_for_status()
        return blob.content
    except (requests.RequestException, KeyError, ValueError) as e:
        log.warning("WhatsApp media download error: %s", e)
        return None
