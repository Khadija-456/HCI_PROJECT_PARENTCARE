"""
messaging.py - the ONLY two ways the system speaks:

    send_to_parent(text)   -> the parent's chat (+ WhatsApp if that is the chosen method)
    notify_family(...)     -> a dashboard notification (+ optional push to the family)

Both always work in-app first, so the demo never depends on an outside service.
"""
import logging

import db

from . import state, telegram_bot, whatsapp
from .config import cfg

log = logging.getLogger("member4")

# Anyone can listen to what is being sent, e.g. the demo prints it nicely.
# A listener is a function:  fn(direction, parent_id, text)   direction = 'parent' or 'family'
listeners = []

# Extra ways to reach the family (SMS, email, Telegram ...).  Add a function:
#   fn(family_dict, parent_dict, alert_type, text, urgent)
family_push_hooks = []


def _emit(direction, parent_id, text):
    for fn in list(listeners):
        try:
            fn(direction, parent_id, text)
        except Exception:  # a broken listener must never stop reminders
            log.exception("listener failed")


def send_to_parent(text, parent_id=None, save_chat=True):
    """Returns {'in_app': True, 'whatsapp': True/False/None}.
    save_chat=False when the message is already in the chat table (e.g. an AI reply)."""
    parent = db.get_parent(parent_id)
    pid = parent["id"]
    if pid is None:
        raise ValueError("No parent registered yet.")
    if save_chat:
        db.save_chat("assistant", text, pid)
    wa = None
    if "whatsapp" in str(parent.get("method", "")).lower() and whatsapp.configured():
        wa = whatsapp.send_text(parent.get("phone"), text)
    tg = None
    chat = state.get_meta(f"tg:parent:{pid}")
    if chat and telegram_bot.configured():
        tg = telegram_bot.send_text(chat, text)
    log.info("-> %s: %s", parent["name"], text)
    _emit("parent", pid, text)
    return {"in_app": True, "whatsapp": wa, "telegram": tg}


def notify_family(parent_id, alert_type, text, urgent=False):
    """Create the dashboard notification (Member 1 shows it) and try extra channels."""
    pid = db.get_parent(parent_id)["id"]
    alert_id = db.create_alert(alert_type, text, urgent=urgent, parent_id=pid)
    log.warning("FAMILY ALERT [%s]%s %s", alert_type, " URGENT" if urgent else "", text)
    push_family(pid, alert_type, text, urgent)
    return alert_id


def push_family(pid, alert_type, text, urgent=False):
    """Send an alert that is ALREADY in the database to the family's phones (WhatsApp / Telegram / hooks).
    Used for my own alerts and for alerts the AI created through db.apply_ai_result."""
    _emit("family", pid, text)
    if cfg.family_alerts_app_only:
        return  # the alert is already in the database: the dashboard shows it, nothing leaves the app
    parent, family = db.get_parent(pid), db.get_family(pid)
    prefix = "URGENT: " if urgent else ""
    if whatsapp.configured() and family.get("phone"):
        whatsapp.send_text(family["phone"], prefix + text)
    chat = state.get_meta(f"tg:family:{pid}")
    if chat and telegram_bot.configured():
        telegram_bot.send_text(chat, prefix + text)
    for hook in list(family_push_hooks):
        try:
            hook(family, parent, alert_type, text, urgent)
        except Exception:
            log.exception("family push hook failed")
