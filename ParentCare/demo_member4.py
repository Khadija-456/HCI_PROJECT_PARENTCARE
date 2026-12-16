"""
demo_member4.py - show the whole Member 4 story without waiting a whole day.

    python demo_member4.py          # "fast-forward": a simulated day runs in ~5 seconds
    python demo_member4.py --live   # real clock, ~90 seconds, uses the real background scheduler

The demo uses its OWN database file (demo_member4.db) - your team's parentcare.db is never touched.
The parent's voice note is simulated (text pretending to be the Whisper result), so no API key is needed.
Everything else is the real code.
"""
import logging
import os
import sys
import time
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["PARENTCARE_DB"] = os.path.join(HERE, "demo_member4.db")
sys.path.insert(0, HERE)

import db  # noqa: E402
from member4 import fallback_ai, inbound, messaging, state, voice  # noqa: E402
from member4.automation import tick  # noqa: E402
from member4.config import cfg  # noqa: E402

logging.getLogger("member4").setLevel(logging.CRITICAL)  # the demo prints its own, nicer lines
PARENT_PHONE = "03007654321"
clock = {"now": None}


def stamp():
    return (clock["now"] or datetime.now()).strftime("%H:%M:%S")


def printer(direction, pid, text):
    if direction == "parent":
        print(f"  {stamp()}  COMPANION -> Ammi   : {text}")
    else:
        print(f"  {stamp()}  >>> FAMILY ALERT (Ayesha's phone) : {text}")


def setup(meds, checkin_times):
    db.reset_db()
    state.init_state()
    state.wipe_state()
    db.save_registration(
        {"name": "Ayesha", "phone": "03001234567", "password": "demo123"},
        {"name": "Ammi", "phone": PARENT_PHONE, "method": "In-app", "checkin_times": checkin_times},
    )
    for name, t, notes in meds:
        db.add_medicine(name, t, "Daily", notes)


def parent_says(text, as_voice=False):
    """The parent replies. as_voice=True pretends the text came out of Whisper."""
    if as_voice:
        original = voice.transcribe
        voice.transcribe = lambda audio, **k: text
        print(f"  {stamp()}  Ammi sends a VOICE NOTE  (Whisper heard: \"{text}\")")
        try:
            inbound.handle_inbound(PARENT_PHONE, audio=b"voice", ai_fn=fallback_ai.get_ai_reply)
        finally:
            voice.transcribe = original
    else:
        print(f"  {stamp()}  Ammi writes            : {text}")
        inbound.handle_inbound(PARENT_PHONE, text=text, ai_fn=fallback_ai.get_ai_reply)


def dashboard(title):
    print(f"\n  ---- DASHBOARD  ({title}) " + "-" * 30)
    for m in db.get_medicines():
        print(f"    medicine  {m['name']:<10} {m['time']:<8} {m['status']}")
    for c in reversed(db.get_checkins()):
        print(f"    check-in  {c['status']:<11} {c['message'][:52]}")
    for n in reversed(db.get_notifications()):
        flag = "URGENT" if n["urgent"] else "info  "
        print(f"    alert     [{flag}] {n['text'][:70]}")
    print("    " + db.get_daily_summary()["text"].replace("\n", "\n    "))
    print()


def fast_forward():
    setup(
        meds=[("Medicine A", "9:00 AM", "After breakfast"), ("Medicine B", "2:00 PM", ""),
              ("Medicine C", "8:00 PM", "Before sleep")],
        checkin_times=["9:00 AM", "2:00 PM", "8:00 PM"],
    )
    messaging.listeners.append(printer)
    day = datetime.now().replace(hour=8, minute=59, second=0, microsecond=0)
    end = day.replace(hour=15, minute=25)
    script = {
        "09:03": lambda: parent_says("Haan beta, maine dawa le li hai.", as_voice=True),
        "15:20": lambda: parent_says("Haan beta, dawa le li. Main so rahi thi."),
    }
    shown = set()
    print("\n=== Scene 1-2: morning - reminder, check-in, mother answers by voice ===")
    now = day
    while now <= end:
        clock["now"] = now
        key = now.strftime("%H:%M")
        if key == "14:00":
            print("\n=== Scene 4: afternoon - mother does not answer ===")
        if key == "09:04" and "m" not in shown:
            shown.add("m"); dashboard("morning")
        for _ in tick(now):
            pass
        if key in script and key not in shown:
            shown.add(key); script[key]()
        if key == "15:03" and "a" not in shown:
            shown.add("a"); print("\n=== Scene 5-6: the daughter opens the dashboard ==="); dashboard("15:03")
        if key == "15:20":
            print("\n=== Mother wakes up and replies ===")
        now += timedelta(minutes=1)
    dashboard("end of demo")


def live():
    cfg.demo_speed()
    nxt = (datetime.now() + timedelta(minutes=1)).replace(second=0, microsecond=0)
    label = nxt.strftime("%I:%M %p").lstrip("0")
    setup(meds=[("Medicine A", label, "After breakfast")], checkin_times=[label])
    messaging.listeners.append(printer)
    from member4.scheduler import ensure_running, stop

    print(f"\nLIVE demo: medicine + check-in are due at {label}. Mother will stay silent.")
    print("Demo speeds: follow-ups after ~9 s, family alerts after ~20 s. Watch the lines below.\n")
    ensure_running()
    deadline = time.time() + 120
    try:
        while time.time() < deadline:
            time.sleep(1)
            if len(db.get_notifications()) >= 2 and time.time() > deadline - 60:
                break
    except KeyboardInterrupt:
        pass
    stop()
    dashboard("live demo finished")


if __name__ == "__main__":
    live() if "--live" in sys.argv else fast_forward()
