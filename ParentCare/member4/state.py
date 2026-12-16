"""
state.py - Member 4's own small memory.

The scheduler runs every 30 seconds.  Without a memory it would send the 9:00
reminder again and again.  So every time we DO something we write one row:
"reminder for medicine 3 sent today".  Before doing anything we check the row.

These rows live in the same SQLite file as Member 2's tables (table m4_events),
so nothing is lost when the app restarts.  Member 2's tables are only READ here
(three tiny helper queries); every change to them goes through db.py functions.
"""
import re
from datetime import datetime

import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS m4_events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL,
    kind      TEXT NOT NULL,
    ref       TEXT NOT NULL DEFAULT '',
    day       TEXT NOT NULL DEFAULT '',
    at        TEXT,
    data      TEXT,
    UNIQUE (parent_id, kind, ref, day)
);
CREATE TABLE IF NOT EXISTS m4_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def init_state():
    with db._db() as c:
        c.executescript(SCHEMA)


def _iso(dt):
    return (dt or datetime.now()).isoformat(timespec="seconds")


def claim(parent_id, kind, ref="", day="", at=None, data=None):
    """Try to record 'this happened'.  True = first time (go ahead and act).
    False = we already did it (do nothing)."""
    with db._db() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO m4_events (parent_id, kind, ref, day, at, data) VALUES (?,?,?,?,?,?)",
            (parent_id, kind, str(ref), day, _iso(at), data),
        )
        return cur.rowcount == 1


def set_event(parent_id, kind, ref="", day="", at=None, data=None):
    """Like claim, but overwrites the old row (used when a time must be refreshed)."""
    with db._db() as c:
        c.execute(
            "INSERT OR REPLACE INTO m4_events (parent_id, kind, ref, day, at, data) VALUES (?,?,?,?,?,?)",
            (parent_id, kind, str(ref), day, _iso(at), data),
        )


def release(parent_id, kind, ref="", day=""):
    """Forget a claim (used when sending failed, so the next tick tries again)."""
    with db._db() as c:
        c.execute(
            "DELETE FROM m4_events WHERE parent_id=? AND kind=? AND ref=? AND day=?",
            (parent_id, kind, str(ref), day),
        )


def get_event(parent_id, kind, ref="", day=""):
    with db._db() as c:
        row = c.execute(
            "SELECT at, data FROM m4_events WHERE parent_id=? AND kind=? AND ref=? AND day=?",
            (parent_id, kind, str(ref), day),
        ).fetchone()
    if not row:
        return None
    try:
        at = datetime.fromisoformat(row["at"])
    except (TypeError, ValueError):
        at = None
    return {"at": at, "data": row["data"]}


def count_events_on_day(parent_id, kind, day_str):
    """How many events of this kind happened on that calendar day (YYYY-MM-DD)."""
    with db._db() as c:
        row = c.execute(
            "SELECT COUNT(*) AS n FROM m4_events WHERE parent_id=? AND kind=? AND substr(at,1,10)=?",
            (parent_id, kind, day_str),
        ).fetchone()
    return row["n"]


def wipe_state():
    with db._db() as c:
        c.execute("DELETE FROM m4_events")
        c.execute("DELETE FROM m4_meta")


def sync_epoch():
    """If Member 2 re-seeds / resets the database, ids start again from 1 and our old
    rows would wrongly say 'already sent'.  We notice a reset (the first family has a
    new creation time) and clear our memory (and the Telegram links, which point at old ids)."""
    with db._db() as c:
        row = c.execute("SELECT created_at FROM families ORDER BY id LIMIT 1").fetchone()
        if not row:
            return
        epoch = str(row["created_at"])
        cur = c.execute("SELECT value FROM m4_meta WHERE key='epoch'").fetchone()
        if cur is None:
            c.execute("INSERT OR REPLACE INTO m4_meta (key, value) VALUES ('epoch', ?)", (epoch,))
        elif cur["value"] != epoch:
            c.execute("DELETE FROM m4_events")
            c.execute("DELETE FROM m4_meta WHERE key LIKE 'tg:%'")
            c.execute("INSERT OR REPLACE INTO m4_meta (key, value) VALUES ('epoch', ?)", (epoch,))


# ---------------------------------------------------------------------------
# tiny key/value store (used for the Telegram links)
# ---------------------------------------------------------------------------
def set_meta(key, value):
    with db._db() as c:
        c.execute("INSERT OR REPLACE INTO m4_meta (key, value) VALUES (?, ?)", (key, str(value)))


def get_meta(key):
    with db._db() as c:
        row = c.execute("SELECT value FROM m4_meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def pid_for_tg_chat(chat_id, role="parent"):
    """Which parent is this Telegram chat linked to?  role = 'parent' or 'family'."""
    with db._db() as c:
        row = c.execute("SELECT key FROM m4_meta WHERE key LIKE ? AND value=? ORDER BY key LIMIT 1",
                        (f"tg:{role}:%", str(chat_id))).fetchone()
    return int(row["key"].rsplit(":", 1)[1]) if row else None


def del_meta_by_value(prefix, value):
    with db._db() as c:
        cur = c.execute("DELETE FROM m4_meta WHERE key LIKE ? AND value=?", (prefix + "%", str(value)))
        return cur.rowcount


# ---------------------------------------------------------------------------
# Small read-only helpers on Member 2's tables
# ---------------------------------------------------------------------------
def all_parent_ids():
    with db._db() as c:
        return [r["id"] for r in c.execute("SELECT id FROM parents ORDER BY id")]


def stale_medicine_ids(parent_id, today_str):
    """Medicines whose status was last changed BEFORE today and is not Pending:
    yesterday's 'Taken' must not count today."""
    with db._db() as c:
        rows = c.execute(
            "SELECT id FROM medicines WHERE parent_id=? AND status<>'Pending' "
            "AND COALESCE(substr(updated_at,1,10),'') < ?",
            (parent_id, today_str),
        ).fetchall()
    return [r["id"] for r in rows]


def checkin_created_at(checkin_id):
    with db._db() as c:
        row = c.execute("SELECT created_at FROM checkins WHERE id=?", (checkin_id,)).fetchone()
    try:
        return datetime.fromisoformat(row["created_at"]) if row and row["created_at"] else None
    except ValueError:
        return None


def last_parent_message(parent_id):
    """(text, datetime) of the newest message the PARENT sent, or None."""
    with db._db() as c:
        row = c.execute(
            "SELECT content, created_at FROM chat WHERE parent_id=? AND role='user' ORDER BY id DESC LIMIT 1",
            (parent_id,),
        ).fetchone()
    if not row:
        return None
    try:
        return row["content"], datetime.fromisoformat(row["created_at"])
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Time and phone helpers
# ---------------------------------------------------------------------------
_TIME_FORMATS = ("%I:%M %p", "%I:%M%p", "%I %p", "%I%p", "%H:%M", "%H.%M")


def parse_clock(text):
    """'9:00 AM', '9 am', '09:00', '21:30'  ->  datetime.time   (None if not a time)"""
    s = str(text or "").strip().upper().replace("A.M.", "AM").replace("P.M.", "PM").replace(".", ":")
    s = " ".join(s.split())
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    return None


_DAY_WORDS = {
    "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "weds": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
}


def runs_today(frequency, weekday):
    """Frequency 'Daily' (or anything without day names) -> every day.
    'Mon, Wed, Fri' -> only those days.   weekday: Monday=0 ... Sunday=6"""
    days = {_DAY_WORDS[w] for w in re.findall(r"[a-z]+", str(frequency or "").lower()) if w in _DAY_WORDS}
    return (not days) or (weekday in days)


def digits(phone):
    return re.sub(r"\D", "", str(phone or ""))


def same_phone(a, b):
    """03007654321 and 923007654321 are the same number (compare the last 10 digits)."""
    da, db_ = digits(a), digits(b)
    return len(da) >= 7 and len(db_) >= 7 and da[-10:] == db_[-10:]


def parent_id_for_phone(phone):
    with db._db() as c:
        rows = c.execute("SELECT id, phone FROM parents").fetchall()
    for r in rows:
        if same_phone(r["phone"], phone):
            return r["id"]
    return None


init_state()
