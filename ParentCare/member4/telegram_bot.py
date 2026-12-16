"""
telegram_bot.py - the Telegram channel (free, token never expires, no ngrok needed).

Setup (2 minutes):
  1. In Telegram open @BotFather -> send /newbot -> choose a name and a username ending in 'bot'.
  2. BotFather replies with a token. Put it in .env:   TELEGRAM_BOT_TOKEN=123456:ABC...
  3. python -m member4.telegram_run       (leave it running)
  4. PARENT: open your bot in Telegram, press Start, send the 6-digit link code
     (the code the family screen shows; `python db.py --seed` also prints one).
  5. FAMILY: in the same bot send   /family <your phone> <your password>
     (demo family from db.py --seed:  /family 03001234567 demo123)
     For a demo with ONE phone you can do both 4 and 5 from the same chat.

How it talks to Telegram: plain HTTPS "long polling" (getUpdates). The bot asks
Telegram "anything new?" so you need NO public link, NO webhook, NO ngrok.

Everything fails soft: with no token configured every function returns False/None.
"""
import logging
import os
import re
import time

import requests

import db

from . import config  # noqa: F401  (importing it loads your .env file)
from . import state

log = logging.getLogger("member4.telegram")
API = "https://api.telegram.org"

# ---------------------------------------------------------------- low level
def _token():
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()


def configured():
    return bool(_token())


def _call(method, params=None, files=None, timeout=15):
    """Call one Telegram method.  Returns the 'result' (can be [] or {}) or None on any failure.
    The token is never written to logs."""
    if not configured():
        return None
    try:
        r = requests.post(f"{API}/bot{_token()}/{method}", data=params or {}, files=files, timeout=timeout)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        log.warning("Telegram %s failed (%s)", method, type(e).__name__)
        return None
    if not data.get("ok"):
        log.warning("Telegram %s refused: %s", method, str(data.get("description", ""))[:120])
        return None
    return data.get("result", {})


def get_me():
    return _call("getMe")


def delete_webhook():
    """Long polling does not work while a webhook is set."""
    return _call("deleteWebhook") is not None


def send_text(chat_id, text):
    if not chat_id:
        return False
    return _call("sendMessage", {"chat_id": str(chat_id), "text": text}) is not None


def send_audio_file(chat_id, path):
    if not chat_id or not os.path.exists(path):
        return False
    with open(path, "rb") as f:
        return _call("sendAudio", {"chat_id": str(chat_id)}, files={"audio": (os.path.basename(path), f)},
                     timeout=40) is not None


def delete_message(chat_id, message_id):
    return _call("deleteMessage", {"chat_id": str(chat_id), "message_id": message_id}) is not None


def get_updates(offset=None, timeout=25):
    params = {"timeout": timeout, "allowed_updates": '["message"]'}
    if offset is not None:
        params["offset"] = offset
    return _call("getUpdates", params, timeout=timeout + 10)


def download_file(file_id):
    """A voice note from the parent -> raw bytes (None on failure)."""
    info = _call("getFile", {"file_id": file_id})
    if not info or not info.get("file_path"):
        return None
    try:
        r = requests.get(f"{API}/file/bot{_token()}/{info['file_path']}", timeout=30)
        r.raise_for_status()
        return r.content
    except requests.RequestException as e:
        log.warning("Telegram download failed (%s)", type(e).__name__)
        return None


# ------------------------------------------------------------ who is who
def parent_chat(pid):
    return state.get_meta(f"tg:parent:{pid}")


def family_chat(pid):
    return state.get_meta(f"tg:family:{pid}")


_login_fails = {}  # chat_id -> list of times (a wrong password can only be tried 5 times per 10 minutes)


def _too_many_fails(chat_id):
    now = time.time()
    fails = [t for t in _login_fails.get(chat_id, []) if now - t < 600]
    _login_fails[chat_id] = fails
    return len(fails) >= 5


WELCOME = ("Assalamualaikum! Main Parent Care Companion hoon.\n\n"
           "Agar aap walid/walida hain: apne bachon se 6 number ka code lein aur wo yahan bhej dein.\n\n"
           "Family member hain? Bhejein:\n/family <aapka phone> <aapka password>")
HELP = ("/start - shuru karein\n"
        "/family <phone> <password> - family ke taur par jurein (alerts milenge)\n"
        "/status - aaj ka khulasa (family)\n"
        "/unlink - is chat ko alag karein")


# --------------------------------------------------------------- commands
def _link_parent(chat_id, code):
    result, reason = db.link_parent(code, client_id=f"tg{chat_id}", return_reason=True)
    if result:
        state.set_meta(f"tg:parent:{result['parent_id']}", chat_id)
        send_text(chat_id, f"Shukriya! Ab main {result['parent_name']} ka khayal rakhunga. "
                           f"Aap mujhe kuch bhi likh sakte hain ya voice message bhej sakte hain.")
        return
    why = {"wrong_code": "Ye code theek nahi hai. Dobara check karein.",
           "used": "Ye code pehle hi istemal ho chuka hai. Bachon se naya code maangein.",
           "expired": "Is code ki muddat khatam ho gayi hai. Bachon se naya code maangein.",
           "too_many_attempts": "Bohat zyada ghalat koshishein. 10 minute baad dobara try karein."}
    send_text(chat_id, why.get(reason, "Code qabool nahi hua."))


def _link_family(chat_id, args, message_id=None):
    if _too_many_fails(chat_id):
        send_text(chat_id, "Too many wrong attempts. Try again in 10 minutes.")
        return
    parts = args.split()
    if len(parts) < 2:
        send_text(chat_id, "Use: /family <phone> <password>")
        return
    pid = db.check_login(parts[0], " ".join(parts[1:]))
    if message_id:  # do not leave the password sitting in the chat
        delete_message(chat_id, message_id)
    if pid is None:
        _login_fails.setdefault(chat_id, []).append(time.time())
        send_text(chat_id, "Phone or password is wrong.")
        return
    _login_fails.pop(chat_id, None)
    state.set_meta(f"tg:family:{pid}", chat_id)
    name = db.get_parent(pid)["name"]
    send_text(chat_id, f"Linked. You will get alerts about {name} here. Send /status for today's summary.")


def _status(chat_id):
    pid = state.pid_for_tg_chat(chat_id, "family")
    if pid is None:
        send_text(chat_id, "This chat is not linked as family. Send /family <phone> <password>.")
        return
    s = db.get_daily_summary(pid)
    lines = [f"{db.get_parent(pid)['name']} - " + s["text"]]
    for m in db.get_medicines(pid):
        lines.append(f"  {m['name']} ({m['time']}): {m['status']}")
    send_text(chat_id, "\n".join(lines))


def _unlink(chat_id):
    n = state.del_meta_by_value("tg:", chat_id)
    send_text(chat_id, "Alag kar diya gaya." if n else "Ye chat kisi se juri nahi thi.")


def _command(chat_id, text, message_id=None):
    cmd, _, args = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    if cmd == "/start":
        send_text(chat_id, WELCOME)
    elif cmd == "/help":
        send_text(chat_id, HELP)
    elif cmd == "/family":
        _link_family(chat_id, args, message_id)
    elif cmd == "/status":
        _status(chat_id)
    elif cmd == "/unlink":
        _unlink(chat_id)
    else:
        send_text(chat_id, HELP)


# ------------------------------------------------------------ one update
def handle_update(update, ai_fn=None):
    """One message from Telegram.  Returns a short word saying what happened (used by tests)."""
    from . import inbound  # imported here to avoid a circular import

    msg = update.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = str(chat.get("id") or "")
    if not chat_id or chat.get("type") != "private":
        return "ignored"  # groups and channels are never answered (privacy)
    text = (msg.get("text") or "").strip()

    if text.startswith("/"):
        _command(chat_id, text, msg.get("message_id"))
        return "command"

    pid = state.pid_for_tg_chat(chat_id, "parent")
    if pid is None:
        if re.fullmatch(r"\d{6}", text):
            _link_parent(chat_id, text)
            return "link"
        send_text(chat_id, WELCOME)
        return "not_linked"

    voice_cb = lambda path: send_audio_file(chat_id, path)  # noqa: E731
    media = msg.get("voice") or msg.get("audio")
    if media:
        data = download_file(media.get("file_id"))
        inbound.handle_for_parent(pid, audio=data or b"", ai_fn=ai_fn, voice_cb=voice_cb)
        return "voice"
    if text:
        inbound.handle_for_parent(pid, text=text, ai_fn=ai_fn, voice_cb=voice_cb)
        return "text"
    return "ignored"
