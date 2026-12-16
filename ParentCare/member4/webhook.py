"""
webhook.py - the door WhatsApp knocks on when the parent sends a message.

Run:   uvicorn member4.webhook:app --port 8000
Then:  expose it with a tunnel (e.g. `ngrok http 8000`) and paste
       https://<your-tunnel>/webhook  into Meta dashboard -> WhatsApp -> Configuration,
       with the same WHATSAPP_VERIFY_TOKEN you put in .env.  Subscribe to 'messages'.

No WhatsApp?  Skip this file - the in-app chat works without it.
"""
import hashlib
import hmac
import logging
import os

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from . import whatsapp
from .inbound import handle_inbound

log = logging.getLogger("member4.webhook")
app = FastAPI(title="Parent Care Companion - WhatsApp webhook")


@app.get("/health")
def health():
    return {"ok": True, "whatsapp_configured": whatsapp.configured()}


@app.get("/webhook")
def verify(mode: str = Query("", alias="hub.mode"),
           token: str = Query("", alias="hub.verify_token"),
           challenge: str = Query("", alias="hub.challenge")):
    expected = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
    if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="verification failed")


def _signature_ok(raw, header):
    secret = os.environ.get("WHATSAPP_APP_SECRET")
    if not secret:
        return True  # signature checking is optional
    good = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, header or "")


def process_payload(payload):
    """Pull every message out of Meta's JSON and handle it."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []) or []:
                sender, kind = msg.get("from"), msg.get("type")
                try:
                    if kind == "text":
                        handle_inbound(sender, text=msg["text"]["body"])
                    elif kind == "audio":
                        data = whatsapp.download_media(msg["audio"]["id"])
                        handle_inbound(sender, audio=data or b"")
                    else:
                        log.info("Ignored a %s message", kind)
                except Exception:
                    log.exception("could not handle a message")


@app.post("/webhook")
async def receive(request: Request, background: BackgroundTasks):
    raw = await request.body()
    if not _signature_ok(raw, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=403, detail="bad signature")
    try:
        payload = await request.json()
    except ValueError:
        return {"ok": False}
    background.add_task(process_payload, payload)  # answer Meta fast, work after
    return {"ok": True}
