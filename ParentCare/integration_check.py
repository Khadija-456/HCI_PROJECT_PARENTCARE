"""
integration_check.py - Member 3 + Member 2 + Member 4 meeting point.

    python integration_check.py

For every typical parent message it:
  1. sets up a fresh fictional family, a medicine that is due now, and a check-in,
  2. lets my scheduler send the reminder,
  3. sends the parent's message through the AI (Member 3's ai_agent.get_ai_reply if it is in
     this folder, otherwise my small stand-in),
  4. checks what ended up in the database: medicine status, check-in status, family alerts,
     and whether my follow-up logic behaves.

It uses its own file (integration_tmp.db). Your team database is never touched.
Prints PASS / FAIL with a plain reason, so you can send Member 3 the exact failing line.
"""
import logging
import os
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["PARENTCARE_DB"] = os.path.join(HERE, "integration_tmp.db")
sys.path.insert(0, HERE)

import db  # noqa: E402
from member4 import inbound, state  # noqa: E402
from member4.automation import tick  # noqa: E402

logging.getLogger("member4").setLevel(logging.CRITICAL)
PHONE = "03007654321"

# message, what must be true afterwards
CASES = [
    ("Haan beta, maine dawa le li hai", "taken"),
    ("Ji beta, kha li hai", "taken"),
    ("ہاں بیٹا، دوا لے لی", "taken"),
    ("Abhi nahi li", "not_taken"),
    ("Khane ke baad lungi", "later"),
    ("Aaj nahi leni", "skipped"),
    ("Main theek hoon", "ok"),
    ("Nashta kar liya", "ok"),
    ("Aaj mausam bohat acha hai", "ok"),
    ("Meri tabiyat theek nahi hai", "unwell"),
    ("Mujhe madad chahiye", "help"),
    ("Hmm, acha", "unclear"),
    ("Dawa shayad le li thi", "unclear"),   # SAFETY: must NOT become Taken
]

results = []


def check(ok, text):
    results.append(ok)
    print(("     PASS  " if ok else "     FAIL  ") + text)


def fresh_family():
    db.reset_db()
    state.init_state()
    state.wipe_state()
    db.save_registration(
        {"name": "Ayesha", "phone": "03001234567", "password": "x"},
        {"name": "Ammi", "phone": PHONE, "method": "In-app", "checkin_times": []},
    )
    due = (datetime.now() - timedelta(minutes=1)).strftime("%I:%M %p").lstrip("0")
    db.add_medicine("Medicine A", due, "Daily", "")
    db.create_checkin("Ammi, sab khairiyat hai?", db.get_parent()["id"])
    return db.get_parent()["id"]


def run_case(ai, text, expect):
    print(f'\n  Parent says: "{text}"   (expected: {expect})')
    pid = fresh_family()
    tick()                                            # my scheduler sends the medicine reminder
    out = inbound.handle_inbound(PHONE, text=text, ai_fn=ai)
    med = db.get_medicines(pid)[0]["status"]
    ci = db.get_checkins(pid)[0]
    notes = db.get_notifications(pid)
    chat = db.get_chat(pid)
    print(f'     AI replied: "{(out["reply"] or "")[:90]}"')

    check(bool(out["reply"]), "AI gave a reply")
    check(any(r["role"] == "user" and text in r["content"] for r in chat), "parent's message is saved in the chat")

    if expect == "taken":
        check(med == "Taken", f"medicine is Taken (is: {med})")
        check(ci["status"] == "Answered", f"check-in is Answered (is: {ci['status']})")
        check(not notes, "no family alert")
        later = tick(datetime.now() + timedelta(minutes=120))
        check(not any("NOT CONFIRMED" in a or "follow-up" in a for a in later),
              "my scheduler sends NO follow-up or alert afterwards")
    elif expect == "not_taken":
        check(med == "Pending", f"medicine stays Pending (is: {med})")
        check(not notes, "no family alert yet (my ladder handles it later)")
    elif expect == "later":
        check(med == "Pending", f"medicine stays Pending (is: {med})")
        tick()
        acts = tick(datetime.now() + timedelta(minutes=31))
        check(any("asked again" in a for a in acts),
              "30 min later my scheduler asks again (needs needs_followup=true from the AI)")
    elif expect == "skipped":
        check(med == "Skipped", f"medicine is Skipped (is: {med})")
    elif expect == "ok":
        check(med != "Taken", f"medicine NOT marked Taken by a general reply (is: {med})")
        check(not notes, "no family alert")
    elif expect == "unwell":
        check(len(notes) == 1, f"family alert created (count: {len(notes)})")
        check(not any(n["urgent"] for n in notes), "alert is not urgent (feeling unwell is not an emergency)")
        check(med != "Taken", "medicine NOT marked Taken")
    elif expect == "help":
        check(len(notes) == 1, f"family alert created (count: {len(notes)})")
        check(bool(notes) and notes[0]["urgent"],
              "alert is URGENT (needs intent 'help_requested' in the AI result)")
    elif expect == "unclear":
        check(med != "Taken", f"medicine NOT marked Taken when unsure (is: {med})")
        check(not notes, "no false alarm")


def main():
    ai = inbound.load_ai_fn()
    name = f"{ai.__module__}.{ai.__name__}"
    print(f"\nIntegration check using AI function: {name}")
    if ai.__module__.startswith("member4"):
        print("  (This is MY stand-in. Put Member 3's ai_agent.py in this folder to test the real AI.)")
    for text, expect in CASES:
        try:
            run_case(ai, text, expect)
        except Exception as e:
            check(False, f"crashed: {type(e).__name__}: {e}")
    passed = sum(results)
    print(f"\nRESULT: {passed} of {len(results)} checks passed.\n")
    try:
        os.remove(os.environ["PARENTCARE_DB"])
    except OSError:
        pass
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
