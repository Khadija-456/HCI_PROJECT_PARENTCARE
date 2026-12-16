"""
try_it.py - play with Member 4's part RIGHT NOW. No frontend, no Member 3 needed.

    python try_it.py

What happens:
  * A fictional family is created in its own file (try_it.db) - your team's database is not touched.
  * A medicine and a check-in are set to fire at the next full minute.
  * The real background scheduler runs at FAST speed (follow-ups after ~9 s, family alerts after ~20 s).
  * YOU are the mother. Type what she would say, or stay silent to watch the family alert appear.

Commands:   /status  show the dashboard    /quit  stop
Try typing: Haan beta, dawa le li   |   Abhi nahi li   |   Khane ke baad lungi   |   Meri tabiyat theek nahi
            Mujhe madad chahiye   |   Main theek hoon

If Member 3's ai_agent.py is in this folder, their AI is used. Otherwise my small keyword stand-in answers.
"""
import logging
import os
import sys
import time
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["PARENTCARE_DB"] = os.path.join(HERE, "try_it.db")
sys.path.insert(0, HERE)

import db  # noqa: E402
from member4 import inbound, messaging, state  # noqa: E402
from member4.config import cfg  # noqa: E402

logging.getLogger("member4").setLevel(logging.CRITICAL)
PHONE = "03007654321"


def show(direction, pid, text):
    now = datetime.now().strftime("%H:%M:%S")
    if direction == "parent":
        print(f"\n  [{now}] COMPANION -> Ammi : {text}")
    else:
        print(f"\n  [{now}] >>> FAMILY ALERT  : {text}")


def status():
    print("\n  ---- DASHBOARD " + "-" * 40)
    for m in db.get_medicines():
        print(f"   medicine  {m['name']:<10} {m['time']:<9} {m['status']}")
    for c in reversed(db.get_checkins()):
        print(f"   check-in  {c['status']:<11} {c['message'][:55]}")
    for n in reversed(db.get_notifications()):
        print(f"   alert     [{'URGENT' if n['urgent'] else 'info'}] {n['text'][:75]}")
    print("   " + db.get_daily_summary()["text"].replace("\n", "\n   "))


def main():
    cfg.demo_speed()
    nxt = (datetime.now() + timedelta(minutes=1)).replace(second=0, microsecond=0)
    label = nxt.strftime("%I:%M %p").lstrip("0")
    db.reset_db()
    state.init_state()
    state.wipe_state()
    db.save_registration(
        {"name": "Ayesha", "phone": "03001234567", "password": "demo123"},
        {"name": "Ammi", "phone": PHONE, "method": "In-app", "checkin_times": [label]},
    )
    db.add_medicine("Medicine A", label, "Daily", "After breakfast")
    messaging.listeners.append(show)

    ai = inbound.load_ai_fn()
    print(f"\nYou are Ammi. A medicine reminder and a check-in will arrive at {label} (in under a minute).")
    print("Type a reply any time, /status to see the dashboard, /quit to stop.\n")

    from member4.scheduler import ensure_running, stop
    ensure_running()
    try:
        while True:
            try:
                line = input().strip()
            except EOFError:
                break
            if not line:
                continue
            if line == "/quit":
                break
            if line == "/status":
                status()
                continue
            inbound.handle_inbound(PHONE, text=line, ai_fn=ai)
    except KeyboardInterrupt:
        pass
    finally:
        stop()
    print("\nBye.")


if __name__ == "__main__":
    main()
