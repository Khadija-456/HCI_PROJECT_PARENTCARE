"""
inbound.py - ONE entry point for anything the parent sends (text or voice note).

    handle_inbound(from_phone, text="...")            # typed WhatsApp message
    handle_inbound(from_phone, audio=<bytes or path>) # WhatsApp voice note

Steps: who is this?  -> (voice -> text) -> Member 3's AI -> make sure the chat is saved
-> send the reply back (text, and a voice note if M4_VOICE_REPLIES=true).

Privacy rule 6 of the project: only the registered parent's number is answered.
A message from any unknown number is ignored.
"""
import importlib
import inspect
import logging
import os

import db

from . import messaging, state, voice, whatsapp
from . import templates as T
from .config import cfg

log = logging.getLogger("member4")


def load_ai_fn():
    """Find Member 3's function.  Order:
       1) env M4_AI_FUNC="module:function"   2) ai_agent:get_ai_reply   3) my small stand-in."""
    candidates = [os.environ.get("M4_AI_FUNC"), "ai_agent:get_ai_reply"]
    for spec in filter(None, candidates):
        try:
            module, func = spec.split(":")
            return getattr(importlib.import_module(module), func)
        except Exception as e:
            log.info("AI function %s not available (%s)", spec, e)
    from .fallback_ai import get_ai_reply

    log.warning("Using the keyword stand-in AI (member4.fallback_ai)")
    return get_ai_reply


def _call_ai(ai_fn, text, pid):
    """Member 3's get_ai_reply(parent_text) may or may not accept parent_id - handle both."""
    if "parent_id" in inspect.signature(ai_fn).parameters:
        return ai_fn(text, parent_id=pid)
    return ai_fn(text)


def _ensure_chat_saved(pid, text, reply):
    """If the AI function did not save the conversation, save it (never twice)."""
    recent = db.get_chat(pid, limit=4)
    if not any(r["role"] == "user" and r["content"] == text for r in recent):
        db.save_chat("user", text, pid)
        if reply:
            db.save_chat("assistant", reply, pid)


def handle_inbound(from_phone, text=None, audio=None, ai_fn=None):
    """WhatsApp / phone entry point.  Returns {"handled": bool, "reply": str|None, "transcript": str|None}."""
    pid = state.parent_id_for_phone(from_phone)
    if pid is None:
        log.warning("Ignored a message from an unregistered number")
        return {"handled": False, "reply": None, "transcript": None}
    return handle_for_parent(pid, text=text, audio=audio, ai_fn=ai_fn, from_phone=from_phone)


def handle_for_parent(pid, text=None, audio=None, ai_fn=None, from_phone=None, voice_cb=None):
    """Same steps for every channel (WhatsApp, Telegram, tests) once we know WHICH parent it is.
    voice_cb(path): optional function that sends a voice reply on that channel."""
    ai_fn = ai_fn or load_ai_fn()
    transcript = None
    if audio is not None:
        transcript = voice.transcribe(audio)
        if not transcript:
            reply = T.NO_VOICE
            db.save_chat("assistant", reply, pid)
            _deliver(pid, reply, from_phone, voice_cb)
            return {"handled": True, "reply": reply, "transcript": None}
        text = transcript

    if not text or not str(text).strip():
        return {"handled": False, "reply": None, "transcript": transcript}

    seen = db.get_notifications(pid, limit=1)
    last_alert_id = seen[0]["id"] if seen else 0
    try:
        reply = _call_ai(ai_fn, text, pid)
    except Exception:
        log.exception("AI failed")
        reply = T.NO_VOICE
    _ensure_chat_saved(pid, text, reply)
    # alerts the AI created (feeling unwell / help) must also reach the family's phone, not only the dashboard
    for n in reversed(db.get_notifications(pid, limit=20)):
        if n["id"] > last_alert_id:
            messaging.push_family(pid, n["type"], n["text"], n["urgent"])
    _deliver(pid, reply, from_phone, voice_cb)
    return {"handled": True, "reply": reply, "transcript": transcript}


def _deliver(pid, reply, from_phone=None, voice_cb=None):
    """Reply already saved in the chat table -> only deliver it."""
    messaging.send_to_parent(reply, pid, save_chat=False)
    if cfg.voice_replies:
        path = voice.speak(reply)
        if path:
            if from_phone and whatsapp.configured():
                whatsapp.send_audio_file(from_phone, path)
            if voice_cb:
                voice_cb(path)
