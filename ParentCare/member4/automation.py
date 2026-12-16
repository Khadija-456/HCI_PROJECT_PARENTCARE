"""
automation.py - the heart of Member 4.

tick() is "look at the clock and do whatever is due".  The scheduler calls it
every 30 seconds.  Every step is safe to repeat: state.claim() makes sure each
message is sent only once.

What one tick does, for each parent:
    1. reset_stale_statuses        yesterday's 'Taken' becomes 'Pending' today
    2. send_due_medicine_reminders 9:00 AM medicine -> reminder message
    3. send_due_checkins           check-in times    -> friendly check-in message
    4. sweep_medicines             still Pending     -> follow-up -> 'Not confirmed' + family alert
    5. sweep_checkins              no answer         -> follow-up -> family alert (gradual, never an "emergency")
    6. sweep_ai_followups          AI said "later"   -> ask again after a while

Time can be faked:  tick(now=datetime(...))  -  that is how the tests and the demo
"fast-forward" a whole day in a second.
"""
import logging
from datetime import datetime, timedelta

import db

from . import messaging, state
from . import templates as T
from .config import cfg

log = logging.getLogger("member4")

PENDING_LIKE = ("Pending", "Not confirmed")


def _day(now):
    return now.strftime("%Y-%m-%d")


def _minutes(a, b):
    return (a - b).total_seconds() / 60.0


# ---------------------------------------------------------------------------
# 1. new day
# ---------------------------------------------------------------------------
def reset_stale_statuses(pid, now):
    acts = []
    for med_id in state.stale_medicine_ids(pid, _day(now)):
        db.update_medicine_status(med_id, "pending")
        acts.append(f"reset medicine {med_id} to Pending (new day)")
    return acts


# ---------------------------------------------------------------------------
# 2. medicine reminders
# ---------------------------------------------------------------------------
def send_due_medicine_reminders(pid, now):
    acts, day = [], _day(now)
    parent = db.get_parent(pid)
    for m in db.get_medicines(pid):
        t = state.parse_clock(m["time"])
        if t is None or not state.runs_today(m.get("frequency"), now.weekday()):
            continue
        sched = datetime.combine(now.date(), t)
        if not (sched <= now < sched + timedelta(minutes=cfg.grace_min)):
            continue  # not due yet, or too late to send sensibly
        if m["status"] in ("Taken", "Skipped"):
            continue  # parent already told us - do not nag
        if not state.claim(pid, "med_remind", m["id"], day, at=now, data=m["time"]):
            continue
        try:
            messaging.send_to_parent(T.med_reminder(parent["name"], m["name"], m["time"], m.get("notes")), pid)
        except Exception:
            state.release(pid, "med_remind", m["id"], day)  # try again next tick
            raise
        acts.append(f"medicine reminder sent: {m['name']} ({m['time']})")
    return acts


# ---------------------------------------------------------------------------
# 3. daily check-ins
# ---------------------------------------------------------------------------
def send_due_checkins(pid, now):
    acts, day = [], _day(now)
    parent = db.get_parent(pid)
    med_times = {state.parse_clock(m["time"]) for m in db.get_medicines(pid)}
    for label in parent["checkin_times"]:
        t = state.parse_clock(label)
        if t is None:
            continue
        start = datetime.combine(now.date(), t)
        if t in med_times:  # do not send two messages in the same minute
            start += timedelta(minutes=cfg.stagger_min)
        if not (start <= now < start + timedelta(minutes=cfg.grace_min)):
            continue
        if not state.claim(pid, "ci_send", t.strftime("%H:%M"), day, at=now):
            continue
        try:
            text = T.checkin(parent["name"], T.period_of(label))
            cid = db.create_checkin(text, pid)
            state.claim(pid, "ci_sent", cid, "", at=now, data=label)
            messaging.send_to_parent(text, pid)
        except Exception:
            state.release(pid, "ci_send", t.strftime("%H:%M"), day)
            raise
        acts.append(f"check-in sent: {label}")
    return acts


# ---------------------------------------------------------------------------
# 4. medicine follow-up and alert
# ---------------------------------------------------------------------------
def sweep_medicines(pid, now):
    acts, day = [], _day(now)
    parent = db.get_parent(pid)
    holding = bool(db.get_followup_checkins(pid))  # parent said "later" (or felt unwell): give them time
    for m in db.get_medicines(pid):
        sent = state.get_event(pid, "med_remind", m["id"], day)
        if not sent or m["status"] not in PENDING_LIKE or holding:
            continue  # holding: parent said "later" - the later-follow-up (step 6) handles it, no nagging
        retry = state.get_event(pid, "med_retry", m["id"], day)
        base = max(sent["at"], retry["at"]) if retry else sent["at"]
        elapsed = _minutes(now, base)
        if m["status"] != "Pending":
            continue  # already 'Not confirmed' and the family knows

        if elapsed >= cfg.med_alert_min:
            state.claim(pid, "med_followup", m["id"], day, at=now)  # too late for a gentle nudge
            if state.claim(pid, "med_alert", m["id"], day, at=now):
                db.update_medicine_status(m["id"], "not_confirmed")
                messaging.notify_family(
                    pid, "medicine_unconfirmed",
                    T.alert_medicine_unconfirmed(parent["name"], m["name"], m["time"]), urgent=False)
                acts.append(f"medicine NOT CONFIRMED + family alert: {m['name']}")
        elif elapsed >= cfg.med_followup_min and state.claim(pid, "med_followup", m["id"], day, at=now):
            messaging.send_to_parent(T.med_followup(parent["name"], m["name"], m["time"]), pid)
            acts.append(f"medicine follow-up sent: {m['name']}")
    return acts


# ---------------------------------------------------------------------------
# 5. missed check-in detection (the gradual ladder)
# ---------------------------------------------------------------------------
def _parent_spoke_since(pid, base, now):
    """The parent wrote ANY message after the check-in -> they are clearly fine and awake."""
    last = state.last_parent_message(pid)
    if last and base <= last[1] <= now + timedelta(minutes=1):
        return last[0]
    return None


def sweep_checkins(pid, now):
    acts = []
    parent = db.get_parent(pid)
    name = parent["name"]
    for ci in db.get_checkins(pid, limit=30):
        cid = ci["id"]
        sent = state.get_event(pid, "ci_sent", cid, "")
        base = sent["at"] if sent else state.checkin_created_at(cid)
        if base is None or base.date() != now.date():
            continue  # only today's check-ins; never alert about old ones
        label = (sent or {}).get("data") or ci["time"]

        if ci["status"] == "Unanswered":
            spoke = _parent_spoke_since(pid, base, now)
            if spoke:  # they replied to something else - that counts as an answer
                db.save_checkin_response(cid, spoke, "Answered")
                acts.append(f"check-in {label} counted as answered (parent wrote a message)")
                continue
            elapsed = _minutes(now, base)
            if elapsed >= cfg.checkin_alert_min:
                state.claim(pid, "ci_followup", cid, "", at=now)  # skip the gentle step if we are very late
                if state.claim(pid, "ci_alert", cid, "", at=now):
                    messaging.notify_family(pid, "missed_checkin", T.alert_missed_checkin(name, label), urgent=False)
                    acts.append(f"FAMILY ALERT: {label} check-in unanswered")
            elif elapsed >= cfg.checkin_followup_min and state.claim(pid, "ci_followup", cid, "", at=now):
                messaging.send_to_parent(T.checkin_followup(name), pid)
                acts.append(f"check-in follow-up sent: {label}")
        elif state.get_event(pid, "ci_alert", cid, "") and state.claim(pid, "ci_recovered", cid, "", at=now):
            messaging.notify_family(pid, "checkin_recovered", T.info_recovered(name, label), urgent=False)
            acts.append(f"parent answered late: {label}")

    # several misses in one day -> ONE stronger (but still calm) message
    n = state.count_events_on_day(pid, "ci_alert", _day(now))
    if n >= cfg.multi_miss_threshold and state.claim(pid, "multi_miss", "", _day(now), at=now):
        messaging.notify_family(pid, "many_missed_checkins", T.alert_many_missed(name, n), urgent=True)
        acts.append(f"FAMILY ALERT (urgent): {n} check-ins missed today")
    return acts


# ---------------------------------------------------------------------------
# 6. follow-ups the AI asked for ("later", "not well" ...)
# ---------------------------------------------------------------------------
def _medicine_waiting_for_answer(pid, now):
    """Latest medicine we reminded about TODAY that is still not Taken/Skipped (or None)."""
    best, best_at = None, None
    for m in db.get_medicines(pid):
        ev = state.get_event(pid, "med_remind", m["id"], _day(now))
        if ev and m["status"] in PENDING_LIKE and (best_at is None or ev["at"] > best_at):
            best, best_at = m, ev["at"]
    return best


def sweep_ai_followups(pid, now):
    acts = []
    name = db.get_parent(pid)["name"]
    for ci in db.get_followup_checkins(pid):
        cid = ci["id"]
        state.claim(pid, "later_seen", cid, "", at=now)  # remember when we first noticed
        seen = state.get_event(pid, "later_seen", cid, "")
        if _minutes(now, seen["at"]) < cfg.later_followup_min:
            continue
        if not state.claim(pid, "later_sent", cid, "", at=now):
            db.clear_followup(cid)
            continue
        med = _medicine_waiting_for_answer(pid, now)
        if med:
            messaging.send_to_parent(T.med_retry(name, med["name"], med["time"]), pid)
            state.set_event(pid, "med_retry", med["id"], _day(now), at=now)
            acts.append(f"asked again about {med['name']} (parent said later)")
        else:
            messaging.send_to_parent(T.wellbeing_followup(name), pid)
            acts.append("asked how the parent feels now")
        db.clear_followup(cid)
    return acts


# ---------------------------------------------------------------------------
# the one function everybody calls
# ---------------------------------------------------------------------------
STEPS = (
    reset_stale_statuses,
    send_due_medicine_reminders,
    send_due_checkins,
    sweep_medicines,
    sweep_checkins,
    sweep_ai_followups,
)


def tick(now=None, parent_ids=None):
    """Do everything that is due right now.  Returns a list of what was done (strings).
    One broken step never stops the others."""
    now = (now or datetime.now()).replace(microsecond=0)
    state.init_state()
    state.sync_epoch()
    actions = []
    for pid in (parent_ids or state.all_parent_ids()):
        for step in STEPS:
            try:
                actions += step(pid, now)
            except Exception:
                log.exception("step %s failed for parent %s", step.__name__, pid)
    return actions
