"""
db.py  -  DATA LAYER for Parent Care Companion  (Member 2)

Everyone else in the team talks to the database ONLY through the functions in
this file.  Nobody else writes SQL.  Think of this file as the storekeeper's
window: you ask, the storekeeper fetches or stores.

Database: SQLite (one file called parentcare.db, created automatically).
Change the location with the environment variable PARENTCARE_DB if needed.

Quick start:
    python db.py --seed      # fills the database with fictional demo data
    python test_db.py        # checks that everything works
"""
import os
import json
import hmac
import sqlite3
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager

DB_PATH = os.environ.get(
    "PARENTCARE_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "parentcare.db"),
)

# ---------------------------------------------------------------------------
# The agreed status words.  Member 1's colour pills depend on these EXACT words.
# ---------------------------------------------------------------------------
MED_STATUSES = ["Taken", "Pending", "Not confirmed", "Skipped"]
CHECKIN_STATUSES = ["Answered", "Unanswered"]

# Link-code safety settings
LINK_CODE_HOURS = 24          # a code stops working after this many hours
MAX_LINK_ATTEMPTS = 5         # wrong tries allowed ...
LINK_ATTEMPT_WINDOW_MIN = 10  # ... within this many minutes (per client_id)
_link_failures = {}           # client_id -> list of failure times (kept in memory)


class FamilyExistsError(ValueError):
    """Raised when someone registers with a phone number that is already taken."""

# Member 3's AI returns lower-case words.  These tables translate them.
_MED_ALIASES = {
    "taken": "Taken",
    "pending": "Pending",
    "not confirmed": "Not confirmed",
    "not_confirmed": "Not confirmed",
    "skipped": "Skipped",
    "not_taken": "Pending",
    "later": "Pending",
}
_CHECKIN_ALIASES = {
    "answered": "Answered",
    "completed": "Answered",
    "unanswered": "Unanswered",
    "missed": "Unanswered",
    # the parent replied, but the AI wants a follow-up: counts as Answered + a follow-up flag
    "needs_followup": "Answered",
    "needs_follow_up": "Answered",
    "followup": "Answered",
    "follow_up": "Answered",
}


# Intents that make the family alert "urgent" (red)
URGENT_INTENTS = {"help_requested", "emergency"}
# Check-in words that mean "the parent replied, but someone still needs to follow up"
_FOLLOWUP_WORDS = {"needs_followup", "needs_follow_up", "followup", "follow_up"}


def _norm(x):
    """'Needs Follow-up', ' NEEDS_FOLLOWUP ' -> 'needs_followup'.  None / '' / 'null' -> None."""
    if x is None:
        return None
    key = str(x).strip().lower().replace("-", "_").replace(" ", "_")
    return None if key in ("", "none", "null") else key


def _truthy(v):
    if isinstance(v, str):
        return v.strip().lower() in ("true", "yes", "1")
    return bool(v)


def _clean_med_status(status):
    key = _norm(status)
    if key not in _MED_ALIASES:
        raise ValueError(f"Unknown medicine status: {status!r}. Use one of {MED_STATUSES}")
    return _MED_ALIASES[key]


def _clean_checkin_status(status):
    key = _norm(status)
    if key not in _CHECKIN_ALIASES:
        raise ValueError(f"Unknown check-in status: {status!r}. Use one of {CHECKIN_STATUSES}")
    return _CHECKIN_ALIASES[key]


# ---------------------------------------------------------------------------
# Connection + tables
# ---------------------------------------------------------------------------
@contextmanager
def _db():
    """Open the SQLite database, save changes if all went well, always release."""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _integrity_errors():
    """The 'this value already exists' error class(es)."""
    return (sqlite3.IntegrityError,)


def init_db():
    """Create the tables if they do not exist yet (safe to call many times)."""
    with _db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS families (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT NOT NULL,
                phone         TEXT NOT NULL UNIQUE,
                password_hash TEXT,
                link_code     TEXT UNIQUE,
                link_code_expires TEXT,
                link_code_used    INTEGER DEFAULT 0,
                created_at    TEXT
            );
            CREATE TABLE IF NOT EXISTS parents (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                family_id     INTEGER NOT NULL REFERENCES families(id),
                name          TEXT NOT NULL,
                phone         TEXT,
                method        TEXT,
                checkin_times TEXT,
                linked        INTEGER DEFAULT 0,
                login_pin_hash TEXT
            );
            CREATE TABLE IF NOT EXISTS medicines (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id  INTEGER NOT NULL REFERENCES parents(id),
                name       TEXT NOT NULL,
                time       TEXT,
                frequency  TEXT,
                notes      TEXT,
                status     TEXT DEFAULT 'Pending',
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS checkins (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id    INTEGER NOT NULL REFERENCES parents(id),
                time         TEXT,
                message      TEXT,
                response     TEXT DEFAULT '',
                status       TEXT DEFAULT 'Unanswered',
                needs_followup INTEGER DEFAULT 0,
                created_at   TEXT,
                responded_at TEXT
            );
            CREATE TABLE IF NOT EXISTS notifications (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id  INTEGER NOT NULL REFERENCES parents(id),
                time       TEXT,
                type       TEXT,
                text       TEXT,
                urgent     INTEGER DEFAULT 0,
                is_read    INTEGER DEFAULT 0,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS med_log (
                med_id    INTEGER NOT NULL,
                parent_id INTEGER NOT NULL,
                day       TEXT NOT NULL,
                status    TEXT,
                PRIMARY KEY (med_id, day)
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token      TEXT PRIMARY KEY,
                parent_id  INTEGER NOT NULL,
                role       TEXT NOT NULL,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS chat (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id  INTEGER NOT NULL REFERENCES parents(id),
                role       TEXT,
                content    TEXT,
                created_at TEXT
            );
            """
        )
        # Upgrade an older database file: add the newer columns if they are missing
        _add_column_if_missing(c, "families", "link_code_expires", "TEXT")
        _add_column_if_missing(c, "families", "link_code_used", "INTEGER DEFAULT 0")
        _add_column_if_missing(c, "notifications", "is_read", "INTEGER DEFAULT 0")
        _add_column_if_missing(c, "checkins", "needs_followup", "INTEGER DEFAULT 0")
        _add_column_if_missing(c, "parents", "login_pin_hash", "TEXT")


def _add_column_if_missing(c, table, column, ddl):
    existing = [r["name"] for r in c.execute(f"PRAGMA table_info({table})")]
    if column not in existing:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _now_display():
    """Friendly time for screens, e.g. '9:05 AM'."""
    return datetime.now().strftime("%I:%M %p").lstrip("0")


def _now_iso():
    """Full timestamp for calculations, e.g. '2026-11-24T09:05:00'."""
    return datetime.now().isoformat(timespec="seconds")


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _utc_iso(dt):
    return dt.isoformat(timespec="seconds")


def _parse_utc(ts):
    try:
        return datetime.fromisoformat(ts) if ts else None
    except ValueError:
        return None


def _hash_password(password, salt=None):
    salt = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${digest}"


def _password_ok(password, stored):
    if not stored or "$" not in stored:
        return False
    salt = stored.split("$", 1)[0]
    return hmac.compare_digest(_hash_password(password, salt), stored)


def _new_link_code(conn):
    """A fresh 6-digit code nobody else is using."""
    while True:
        code = f"{secrets.randbelow(10**6):06d}"
        if not conn.execute("SELECT 1 FROM families WHERE link_code = ?", (code,)).fetchone():
            return code


class AmbiguousParentError(ValueError):
    """Raised when a call did not say WHICH parent it is about and more than one family exists."""


def _pid(conn, parent_id=None):
    """Which parent are we talking about?

    A call should always say which parent it means. For the one-family demo / old scripts we
    still allow "no parent given" - but ONLY while exactly one parent exists. As soon as there
    are two or more, guessing could show one family's data to another, so we refuse instead."""
    if parent_id is not None:
        return parent_id
    rows = conn.execute("SELECT id FROM parents ORDER BY id LIMIT 2").fetchall()
    if len(rows) > 1:
        raise AmbiguousParentError("parent_id is required when more than one family is registered.")
    return rows[0]["id"] if rows else None


# ===========================================================================
# 1. PROFILES   (Member 1's contract)
# ===========================================================================
def get_family(parent_id=None):
    """-> dict: name, phone   (the child / family member)"""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute(
            "SELECT f.name, f.phone FROM families f JOIN parents p ON p.family_id = f.id WHERE p.id = ?",
            (pid,),
        ).fetchone()
    return {"name": row["name"], "phone": row["phone"]} if row else {"name": "", "phone": ""}


def get_parent(parent_id=None):
    """-> dict: name, phone, method, checkin_times (list of strings), plus id and linked"""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute("SELECT * FROM parents WHERE id = ?", (pid,)).fetchone()
    if not row:
        return {"id": None, "name": "", "phone": "", "method": "", "checkin_times": [], "linked": False}
    return {
        "id": row["id"],
        "name": row["name"],
        "phone": row["phone"],
        "method": row["method"],
        "checkin_times": json.loads(row["checkin_times"] or "[]"),
        "linked": bool(row["linked"]),
    }


def family_exists(phone):
    """True if a family is already registered with this phone number."""
    with _db() as c:
        row = c.execute("SELECT 1 FROM families WHERE phone = ?", (str(phone).strip(),)).fetchone()
    return row is not None


def _set_new_link_code(c, family_id):
    """Give this family a brand-new code that is valid for LINK_CODE_HOURS and not used yet."""
    code = _new_link_code(c)
    expires = _utc_iso(_utc_now() + timedelta(hours=LINK_CODE_HOURS))
    c.execute(
        "UPDATE families SET link_code = ?, link_code_expires = ?, link_code_used = 0 WHERE id = ?",
        (code, expires, family_id),
    )
    return code


def save_registration(family, parent):
    """Create a NEW family + parent.

    family = {"name", "phone", "password" (optional)}
    parent = {"name", "phone", "method", "checkin_times" (list or 'a, b, c')}

    If this phone number is already registered it raises FamilyExistsError and
    changes NOTHING (nobody can take over an existing family or its password).
    Returns the 6-digit link code (valid for 24 hours, works once).
    """
    phone = str(family["phone"]).strip()
    times = parent.get("checkin_times", [])
    if isinstance(times, str):
        times = [t.strip() for t in times.split(",") if t.strip()]
    pw = _hash_password(family["password"]) if family.get("password") else None

    with _db() as c:
        if c.execute("SELECT 1 FROM families WHERE phone = ?", (phone,)).fetchone():
            raise FamilyExistsError("A family with this phone number is already registered.")
        try:
            cur = c.execute(
                "INSERT INTO families (name, phone, password_hash, created_at) VALUES (?,?,?,?)",
                (family["name"], phone, pw, _now_iso()),
            )
        except _integrity_errors():
            raise FamilyExistsError("A family with this phone number is already registered.")
        fid = cur.lastrowid
        c.execute(
            "INSERT INTO parents (family_id, name, phone, method, checkin_times) VALUES (?,?,?,?,?)",
            (fid, parent["name"], parent.get("phone", ""), parent.get("method", ""), json.dumps(times)),
        )
        code = _set_new_link_code(c, fid)
    return code


def update_profile(parent_id=None, family=None, parent=None):
    """Edit an EXISTING family / parent (name, phone, method, checkin_times).
    It never touches the password. Use change_password for that."""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute("SELECT family_id FROM parents WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise ValueError("No such parent.")
        fid = row["family_id"]
        if family:
            if "phone" in family:
                phone = str(family["phone"]).strip()
                if c.execute("SELECT 1 FROM families WHERE phone = ? AND id <> ?", (phone, fid)).fetchone():
                    raise FamilyExistsError("Another family already uses this phone number.")
                c.execute("UPDATE families SET phone = ? WHERE id = ?", (phone, fid))
            if "name" in family:
                c.execute("UPDATE families SET name = ? WHERE id = ?", (family["name"], fid))
        if parent:
            for field in ("name", "phone", "method"):
                if field in parent:
                    c.execute(f"UPDATE parents SET {field} = ? WHERE id = ?", (parent[field], pid))
            if "checkin_times" in parent:
                times = parent["checkin_times"]
                if isinstance(times, str):
                    times = [t.strip() for t in times.split(",") if t.strip()]
                c.execute("UPDATE parents SET checkin_times = ? WHERE id = ?", (json.dumps(times), pid))


# ===========================================================================
# 2. LOGIN AND LINKING   (the 6-digit code idea)
# ===========================================================================
def check_login(phone, password):
    """Correct phone + password -> returns that family's parent_id (a number).
    Wrong -> returns None.   (`if check_login(...):` still works as before.)"""
    with _db() as c:
        row = c.execute(
            "SELECT f.password_hash AS ph, "
            "(SELECT id FROM parents WHERE family_id = f.id ORDER BY id LIMIT 1) AS pid "
            "FROM families f WHERE f.phone = ?",
            (str(phone).strip(),),
        ).fetchone()
    if row and row["pid"] is not None and _password_ok(password, row["ph"]):
        return row["pid"]
    return None


def get_parent_id_for_phone(phone):
    """parent_id of the family with this phone, or None. No password check:
    only call it for someone who has already logged in."""
    with _db() as c:
        row = c.execute(
            "SELECT p.id FROM parents p JOIN families f ON p.family_id = f.id WHERE f.phone = ? ORDER BY p.id LIMIT 1",
            (str(phone).strip(),),
        ).fetchone()
    return row["id"] if row else None


def change_password(phone, old_password, new_password):
    """True if the password was changed. The OLD password is required."""
    if check_login(phone, old_password) is None:
        return False
    with _db() as c:
        c.execute(
            "UPDATE families SET password_hash = ? WHERE phone = ?",
            (_hash_password(new_password), str(phone).strip()),
        )
    return True


def _link_state(code, expires, used):
    exp = _parse_utc(expires)
    expired = exp is None or _utc_now() >= exp
    used = bool(used)
    return {"code": code, "expires_at": expires, "used": used, "expired": expired,
            "valid": (not used) and (not expired)}


def get_link_code_info(parent_id=None):
    """-> dict: code, expires_at (UTC text), used, expired, valid   (or None)"""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute(
            "SELECT f.link_code AS code, f.link_code_expires AS exp, f.link_code_used AS used "
            "FROM families f JOIN parents p ON p.family_id = f.id WHERE p.id = ?",
            (pid,),
        ).fetchone()
    if not row or not row["code"]:
        return None
    return _link_state(row["code"], row["exp"], row["used"])


def get_link_code(parent_id=None):
    """The code to show on the child's screen, or None if it is used or expired
    (then show a 'Generate new code' button that calls regenerate_link_code)."""
    info = get_link_code_info(parent_id)
    return info["code"] if info and info["valid"] else None


def regenerate_link_code(parent_id=None):
    """Make a fresh 24-hour code (the old one stops working). Returns the new code."""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute("SELECT family_id FROM parents WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise ValueError("No such parent.")
        return _set_new_link_code(c, row["family_id"])


def _recent_link_failures(key):
    cutoff = _utc_now() - timedelta(minutes=LINK_ATTEMPT_WINDOW_MIN)
    fails = [t for t in _link_failures.get(key, []) if t > cutoff]
    _link_failures[key] = fails
    return fails


def link_parent(code, client_id=None, return_reason=False):
    """The parent types the 6-digit code.

    Works ONCE and only within 24 hours. Success -> {"parent_id","parent_name","family_name"}.
    Failure -> None.
    return_reason=True gives (result, reason) with reason one of:
        "ok", "wrong_code", "used", "expired", "too_many_attempts"
    client_id: any text that identifies this visitor (e.g. a random id kept in the
    Streamlit session). After MAX_LINK_ATTEMPTS failures in LINK_ATTEMPT_WINDOW_MIN
    minutes that visitor is blocked for the rest of the window.
    """
    def out(result, reason):
        return (result, reason) if return_reason else result

    key = client_id or "global"
    if len(_recent_link_failures(key)) >= MAX_LINK_ATTEMPTS:
        return out(None, "too_many_attempts")

    code = str(code).strip()
    reason = "ok"
    result = None
    with _db() as c:
        row = c.execute(
            "SELECT f.id AS fid, f.name AS fname, f.link_code_expires AS exp, f.link_code_used AS used, "
            "p.id AS pid, p.name AS pname "
            "FROM families f JOIN parents p ON p.family_id = f.id WHERE f.link_code = ?",
            (code,),
        ).fetchone()
        if not row:
            reason = "wrong_code"
        else:
            state = _link_state(code, row["exp"], row["used"])
            if state["used"]:
                reason = "used"
            elif state["expired"]:
                reason = "expired"
            else:
                # the "AND link_code_used = 0" makes this safe even if two phones try at once
                cur = c.execute(
                    "UPDATE families SET link_code_used = 1 WHERE id = ? AND link_code_used = 0", (row["fid"],)
                )
                if cur.rowcount == 0:
                    reason = "used"
                else:
                    c.execute("UPDATE parents SET linked = 1 WHERE id = ?", (row["pid"],))
                    result = {"parent_id": row["pid"], "parent_name": row["pname"], "family_name": row["fname"]}

    if result is None:
        _link_failures.setdefault(key, []).append(_utc_now())
    else:
        _link_failures.pop(key, None)
    return out(result, reason)


# ---------------------------------------------------------------------------
# Parent login after the first link: phone number + short PIN (no new 6-digit code needed)
# ---------------------------------------------------------------------------
PIN_MIN_LEN, PIN_MAX_LEN = 4, 6


def _digits(text):
    return "".join(ch for ch in str(text or "") if ch.isdigit())


def parent_has_pin(parent_id):
    """True once the parent has chosen a phone + PIN (so they can log in again without a code)."""
    with _db() as c:
        row = c.execute("SELECT login_pin_hash AS h FROM parents WHERE id = ?", (parent_id,)).fetchone()
    return bool(row and row["h"])


def set_parent_login(parent_id, phone, pin):
    """The parent chooses the phone number + PIN they will use to log in from now on.
    Raises ValueError (with a short reason code) when something is not acceptable."""
    phone_digits, pin = _digits(phone), str(pin or "").strip()
    if len(phone_digits) < 10:
        raise ValueError("bad_phone")
    if not pin.isdigit() or not (PIN_MIN_LEN <= len(pin) <= PIN_MAX_LEN):
        raise ValueError("bad_pin")
    with _db() as c:
        me = c.execute(
            "SELECT p.id, f.phone AS fphone FROM parents p JOIN families f ON f.id = p.family_id WHERE p.id = ?",
            (parent_id,),
        ).fetchone()
        if not me:
            raise ValueError("no_parent")
        if _digits(me["fphone"])[-10:] == phone_digits[-10:]:
            raise ValueError("same_as_family")
        for r in c.execute("SELECT id, phone FROM parents WHERE login_pin_hash IS NOT NULL AND id != ?", (parent_id,)).fetchall():
            if _digits(r["phone"])[-10:] == phone_digits[-10:]:
                raise ValueError("phone_taken")
        c.execute("UPDATE parents SET phone = ?, login_pin_hash = ? WHERE id = ?",
                  (str(phone).strip(), _hash_password(pin), parent_id))


def parent_login(phone, pin, client_id=None):
    """Linked parent logs in with phone + PIN.  -> (parent_id or None, reason)
    reason: "ok", "wrong", "too_many_attempts".  Wrong tries are rate-limited per client_id."""
    key = "pin:" + (client_id or "global")
    if len(_recent_link_failures(key)) >= MAX_LINK_ATTEMPTS:
        return None, "too_many_attempts"
    phone_digits, pin = _digits(phone), str(pin or "").strip()
    found = None
    if len(phone_digits) >= 10:
        with _db() as c:
            rows = c.execute("SELECT id, phone, login_pin_hash AS h FROM parents "
                             "WHERE linked = 1 AND login_pin_hash IS NOT NULL").fetchall()
        for r in rows:
            if _digits(r["phone"])[-10:] == phone_digits[-10:] and _password_ok(pin, r["h"]):
                found = r["id"]
                break
    if found is None:
        _link_failures.setdefault(key, []).append(_utc_now())
        return None, "wrong"
    _link_failures.pop(key, None)
    return found, "ok"


# ===========================================================================
# 3. MEDICINES
# ===========================================================================
def get_medicines(parent_id=None):
    """-> list of dicts: id, name, time, frequency, notes, status"""
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT id, name, time, frequency, notes, status FROM medicines WHERE parent_id = ? ORDER BY id",
            (pid,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_medicine(name, time, frequency, notes="", parent_id=None):
    """Save a new medicine with status 'Pending'. Returns its id."""
    with _db() as c:
        pid = _pid(c, parent_id)
        if pid is None:
            raise ValueError("Register a parent first (save_registration).")
        cur = c.execute(
            "INSERT INTO medicines (parent_id, name, time, frequency, notes, status, updated_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (pid, name, time, frequency, notes or "", "Pending", _now_iso()),
        )
        return cur.lastrowid


def delete_medicine(med_id, parent_id=None):
    """Delete a medicine. If parent_id is given, only that parent's own medicine can be deleted."""
    with _db() as c:
        if parent_id is None:
            c.execute("DELETE FROM medicines WHERE id = ?", (med_id,))
        else:
            c.execute("DELETE FROM medicines WHERE id = ? AND parent_id = ?", (med_id, parent_id))


def update_medicine_status(med_id, status):
    """For Member 3 (parent confirms) and Member 4 (no answer -> 'Not confirmed').
    Accepts 'Taken' or 'taken' etc."""
    status = _clean_med_status(status)
    with _db() as c:
        c.execute(
            "UPDATE medicines SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now_iso(), med_id),
        )
        row = c.execute("SELECT parent_id FROM medicines WHERE id = ?", (med_id,)).fetchone()
        if row:
            c.execute(
                "INSERT OR REPLACE INTO med_log (med_id, parent_id, day, status) VALUES (?,?,?,?)",
                (med_id, row["parent_id"], datetime.now().strftime("%Y-%m-%d"), status),
            )


def reset_daily_medicine_statuses(parent_id=None):
    """For Member 4: call once every morning so every medicine starts the day as 'Pending'."""
    with _db() as c:
        pid = _pid(c, parent_id)
        c.execute("UPDATE medicines SET status = 'Pending', updated_at = ? WHERE parent_id = ?", (_now_iso(), pid))


def find_medicine_for_now(parent_id=None):
    """For Member 3: which medicine is the parent most likely answering about?

    Best guess = the medicine whose time has already passed today and is not Taken/Skipped yet
    (the most recent one). If none is due yet, the first one not Taken. None if all are Taken.
    """
    meds = get_medicines(parent_id)
    now = datetime.now()
    due = []
    for m in meds:
        if m["status"] in ("Taken", "Skipped"):
            continue
        t = None
        for fmt in ("%I:%M %p", "%I:%M%p", "%I %p", "%H:%M"):
            try:
                t = datetime.strptime(str(m["time"]).strip().upper(), fmt).time()
                break
            except ValueError:
                continue
        if t is not None and datetime.combine(now.date(), t) <= now:
            due.append((datetime.combine(now.date(), t), m))
    if due:
        return max(due, key=lambda x: x[0])[1]
    for m in meds:
        if m["status"] != "Taken":
            return m
    return None


# ===========================================================================
# 4. CHECK-INS
# ===========================================================================
def create_checkin(message, parent_id=None):
    """For Member 4: log that a check-in message was just sent. Status starts 'Unanswered'.
    Returns the check-in id."""
    with _db() as c:
        pid = _pid(c, parent_id)
        cur = c.execute(
            "INSERT INTO checkins (parent_id, time, message, response, status, created_at) VALUES (?,?,?,?,?,?)",
            (pid, _now_display(), message, "", "Unanswered", _now_iso()),
        )
        return cur.lastrowid


def save_checkin_response(checkin_id, response, status="Answered", needs_followup=None):
    """For Member 3 / 4: the parent replied. Saves the text and flips the status.
    status 'needs_followup' means: replied (so 'Answered') but still needs a follow-up."""
    if needs_followup is None and _norm(status) in _FOLLOWUP_WORDS:
        needs_followup = True
    status = _clean_checkin_status(status)
    with _db() as c:
        c.execute(
            "UPDATE checkins SET response = ?, status = ?, responded_at = ? WHERE id = ?",
            (response, status, _now_iso(), checkin_id),
        )
        if needs_followup is not None:
            c.execute(
                "UPDATE checkins SET needs_followup = ? WHERE id = ?", (1 if needs_followup else 0, checkin_id)
            )


def mark_checkin_followup(checkin_id, needs_followup=True):
    """Set or clear the 'needs follow-up' flag on one check-in."""
    with _db() as c:
        c.execute("UPDATE checkins SET needs_followup = ? WHERE id = ?", (1 if needs_followup else 0, checkin_id))


def clear_followup(checkin_id):
    mark_checkin_followup(checkin_id, False)


def get_checkins(parent_id=None, limit=50):
    """-> list of dicts: id, time, message, response, status, needs_followup   (newest first)"""
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT id, time, message, response, status, COALESCE(needs_followup, 0) AS needs_followup, "
            "created_at, responded_at FROM checkins WHERE parent_id = ? ORDER BY id DESC LIMIT ?",
            (pid, limit),
        ).fetchall()
    return [dict(r, needs_followup=bool(r["needs_followup"])) for r in rows]


def get_followup_checkins(parent_id=None):
    """For Member 4: check-ins where the parent replied but a follow-up is still needed (newest first)."""
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT id, time, message, response, status FROM checkins "
            "WHERE parent_id = ? AND needs_followup = 1 ORDER BY id DESC",
            (pid,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_latest_unanswered_checkin(parent_id=None):
    """For Member 3: the check-in the parent is probably replying to (or None)."""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute(
            "SELECT id, time, message, response, status FROM checkins "
            "WHERE parent_id = ? AND status = 'Unanswered' ORDER BY id DESC LIMIT 1",
            (pid,),
        ).fetchone()
    return dict(row) if row else None


def get_overdue_checkins(minutes, parent_id=None):
    """For Member 4: check-ins still 'Unanswered' that were sent more than `minutes` ago."""
    cutoff = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT id, time, message, response, status FROM checkins "
            "WHERE parent_id = ? AND status = 'Unanswered' AND created_at <= ? ORDER BY id",
            (pid, cutoff),
        ).fetchall()
    return [dict(r) for r in rows]


# ===========================================================================
# 5. NOTIFICATIONS / ALERTS
# ===========================================================================
def create_alert(type, text, urgent=False, parent_id=None):
    """For Member 3 and 4: add a notification for the family. Returns its id."""
    with _db() as c:
        pid = _pid(c, parent_id)
        cur = c.execute(
            "INSERT INTO notifications (parent_id, time, type, text, urgent, created_at) VALUES (?,?,?,?,?,?)",
            (pid, _now_display(), type, text, 1 if urgent else 0, _now_iso()),
        )
        return cur.lastrowid


def get_notifications(parent_id=None, limit=50, unread_only=False):
    """-> list of dicts: id, time, type, text, urgent (True/False), read (True/False)   (newest first)"""
    with _db() as c:
        pid = _pid(c, parent_id)
        sql = "SELECT id, time, type, text, urgent, is_read FROM notifications WHERE parent_id = ?"
        if unread_only:
            sql += " AND COALESCE(is_read, 0) = 0"
        sql += " ORDER BY id DESC LIMIT ?"
        rows = c.execute(sql, (pid, limit)).fetchall()
    return [
        {"id": r["id"], "time": r["time"], "type": r["type"], "text": r["text"],
         "urgent": bool(r["urgent"]), "read": bool(r["is_read"])}
        for r in rows
    ]


def get_unread_count(parent_id=None):
    """The number to show on the bell."""
    with _db() as c:
        pid = _pid(c, parent_id)
        row = c.execute(
            "SELECT COUNT(*) AS n FROM notifications WHERE parent_id = ? AND COALESCE(is_read, 0) = 0", (pid,)
        ).fetchone()
    return row["n"]


def mark_notification_read(notification_id, parent_id=None):
    """Mark one notification as read. If parent_id is given, it must belong to that parent."""
    with _db() as c:
        if parent_id is None:
            c.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,))
        else:
            c.execute(
                "UPDATE notifications SET is_read = 1 WHERE id = ? AND parent_id = ?", (notification_id, parent_id)
            )


def mark_all_notifications_read(parent_id=None):
    with _db() as c:
        pid = _pid(c, parent_id)
        c.execute("UPDATE notifications SET is_read = 1 WHERE parent_id = ?", (pid,))


# ===========================================================================
# 6. CHAT
# ===========================================================================
def save_chat(role, content, parent_id=None):
    """role is 'user' (the parent) or 'assistant' (the companion)."""
    with _db() as c:
        pid = _pid(c, parent_id)
        c.execute(
            "INSERT INTO chat (parent_id, role, content, created_at) VALUES (?,?,?,?)",
            (pid, role, content, _now_iso()),
        )


def get_chat(parent_id=None, limit=100):
    """-> list of dicts: role, content   (oldest first, like a real chat)"""
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT role, content FROM (SELECT id, role, content FROM chat WHERE parent_id = ? "
            "ORDER BY id DESC LIMIT ?) AS recent ORDER BY id",
            (pid, limit),
        ).fetchall()
    return [dict(r) for r in rows]


# ===========================================================================
# 7. THE BRIDGE TO MEMBER 3  -  one call saves everything the AI decided
# ===========================================================================
def apply_ai_result(result, parent_text="", med_id=None, checkin_id=None, parent_id=None):
    """Member 3 passes the AI's output here (a dict, or the raw JSON text).

    result keys: intent, confidence, medicine_status, checkin_status,
                 needs_followup, alert_family, alert_reason, reply
    med_id / checkin_id: which medicine / check-in the parent was answering (optional)

    What it does, in order: saves both chat lines, updates the medicine, updates the
    check-in (a reply counts as 'Answered'; needs_followup keeps a follow-up flag),
    and creates a family alert if the AI asked for one.

    It never crashes on a strange AI value: anything it cannot understand is skipped
    and listed in the returned dict, e.g.
        {"saved": [...], "skipped": ["Unknown medicine status: 'banana' ..."], "needs_followup": False}
    """
    if isinstance(result, str):
        result = json.loads(result)
    saved, skipped = [], []

    if parent_text:
        save_chat("user", parent_text, parent_id)
        saved.append("chat_user")
    if result.get("reply"):
        save_chat("assistant", result["reply"], parent_id)
        saved.append("chat_reply")

    med_status = _norm(result.get("medicine_status"))
    if med_status and med_id is not None:
        try:
            update_medicine_status(med_id, med_status)
            saved.append("medicine_status")
        except ValueError as e:
            skipped.append(str(e))

    ci_status = _norm(result.get("checkin_status"))
    followup = _truthy(result.get("needs_followup")) or ci_status in _FOLLOWUP_WORDS
    if checkin_id is not None:
        if ci_status:
            try:
                save_checkin_response(checkin_id, parent_text, ci_status, needs_followup=followup)
                saved.append("checkin_status")
            except ValueError as e:
                skipped.append(str(e))
        elif followup:
            mark_checkin_followup(checkin_id, True)
            saved.append("needs_followup")

    if _truthy(result.get("alert_family")):
        intent = _norm(result.get("intent")) or "alert"
        create_alert(
            type=intent,
            text=result.get("alert_reason") or "The parent needs attention.",
            urgent=(intent in URGENT_INTENTS),
            parent_id=parent_id,
        )
        saved.append("alert")

    return {"saved": saved, "skipped": skipped, "needs_followup": followup}


# ===========================================================================
# 8. DAILY SUMMARY  (Feature 6.5)
# ===========================================================================
def get_daily_summary(parent_id=None):
    """-> dict with counts and a ready-made text block for the dashboard."""
    today = datetime.now().strftime("%Y-%m-%d")
    meds = get_medicines(parent_id)
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT time, status, COALESCE(needs_followup, 0) AS needs_followup FROM checkins "
            "WHERE parent_id = ? AND created_at LIKE ? ORDER BY id",
            (pid, today + "%"),
        ).fetchall()
    taken = sum(1 for m in meds if m["status"] == "Taken")
    answered = sum(1 for r in rows if r["status"] == "Answered")
    lines = [
        "Today's Summary:",
        f"- Check-ins answered: {answered} out of {len(rows)}",
        f"- Medicine confirmations: {taken} out of {len(meds)}",
    ]
    for r in rows:
        if r["status"] == "Unanswered" or r["needs_followup"]:
            lines.append(f"- Follow-up required: {r['time']} check-in")
    return {
        "meds_taken": taken,
        "meds_total": len(meds),
        "checkins_answered": answered,
        "checkins_total": len(rows),
        "text": "\n".join(lines),
    }


# ===========================================================================
# 8b. EXTRA FOR THE INTEGRATED APP: today's check-ins, weekly history, sessions
# ===========================================================================
def get_today_checkins(parent_id=None):
    """Only today's check-ins (oldest first) - the dashboard KPIs must not mix in old days."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute(
            "SELECT id, time, message, response, status, COALESCE(needs_followup, 0) AS needs_followup, "
            "created_at, responded_at FROM checkins WHERE parent_id = ? AND created_at LIKE ? ORDER BY id",
            (pid, today + "%"),
        ).fetchall()
    return [dict(r, needs_followup=bool(r["needs_followup"])) for r in rows]


def get_weekly_adherence(parent_id=None, days=7, meds=None):
    """-> list (oldest first) of {day, label, taken, total, pct}. pct is None when nothing was recorded that day.
    Built from real history (med_log), not sample numbers. Today uses the live statuses.
    Pass meds=<already loaded medicines> to save one database call."""
    if meds is None:
        meds = get_medicines(parent_id)
    total = len(meds)
    first_day = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with _db() as c:
        pid = _pid(c, parent_id)
        rows = c.execute("SELECT day, status FROM med_log WHERE parent_id = ? AND day >= ?", (pid, first_day)).fetchall()
    by_day = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r["status"])
    out = []
    for i in range(days - 1, -1, -1):
        d = datetime.now() - timedelta(days=i)
        day = d.strftime("%Y-%m-%d")
        if i == 0:
            taken = sum(1 for m in meds if m["status"] == "Taken")
            pct = round(taken / total * 100) if total else None
        else:
            statuses = by_day.get(day, [])
            taken = sum(1 for st_ in statuses if st_ == "Taken")
            pct = round(taken / total * 100) if statuses and total else None
        out.append({"day": day, "label": "Today" if i == 0 else d.strftime("%a"), "taken": taken, "total": total, "pct": pct})
    return out


def get_parent_and_family(parent_id):
    """(parent dict, family dict) in ONE database call - the app needs both on every screen."""
    with _db() as c:
        row = c.execute(
            "SELECT p.id AS pid, p.name AS pname, p.phone AS pphone, p.method AS pmethod, p.checkin_times AS ptimes, "
            "p.linked AS plinked, f.name AS fname, f.phone AS fphone "
            "FROM parents p JOIN families f ON f.id = p.family_id WHERE p.id = ?", (parent_id,)).fetchone()
    if not row:
        return ({"id": None, "name": "", "phone": "", "method": "", "checkin_times": [], "linked": False},
                {"name": "", "phone": ""})
    return ({"id": row["pid"], "name": row["pname"], "phone": row["pphone"], "method": row["pmethod"],
             "checkin_times": json.loads(row["ptimes"] or "[]"), "linked": bool(row["plinked"])},
            {"name": row["fname"], "phone": row["fphone"]})


def get_live_fingerprint(parent_id):
    """A small tuple that changes whenever the chat, notifications, medicine statuses or check-ins change.
    ONE cheap query (the 5-second live refresh used to run four, including a 300-row chat download)."""
    with _db() as c:
        row = c.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM chat WHERE parent_id = ?) AS chats, "
            "(SELECT COUNT(*) FROM notifications WHERE parent_id = ?) AS notes, "
            "(SELECT COUNT(*) FROM notifications WHERE parent_id = ? AND COALESCE(is_read, 0) = 0) AS unread, "
            "(SELECT COUNT(*) FROM medicines WHERE parent_id = ?) AS meds, "
            "(SELECT COALESCE(SUM(id * (CASE status WHEN 'Taken' THEN 1 WHEN 'Pending' THEN 2 WHEN 'Not confirmed' THEN 3 "
            "WHEN 'Skipped' THEN 4 ELSE 5 END)), 0) FROM medicines WHERE parent_id = ?) AS medstate, "
            "(SELECT COUNT(*) FROM checkins WHERE parent_id = ?) AS cis, "
            "(SELECT COALESCE(SUM(id * (CASE status WHEN 'Answered' THEN 1 ELSE 2 END) * (COALESCE(needs_followup, 0) + 1)), 0) "
            "FROM checkins WHERE parent_id = ?) AS cistate",
            (parent_id,) * 7).fetchone()
    return tuple(int(row[k] or 0) for k in ("chats", "notes", "unread", "meds", "medstate", "cis", "cistate"))


SESSION_DAYS = 30


def create_session(parent_id, role):
    """Remember a logged-in browser (so a page refresh does not log the person out / burn the one-time code).
    role = 'family' or 'parent'. Returns a random token."""
    token = secrets.token_urlsafe(24)
    with _db() as c:
        c.execute("INSERT INTO sessions (token, parent_id, role, created_at) VALUES (?,?,?,?)",
                  (token, parent_id, role, _utc_iso(_utc_now())))
    return token


def get_session(token):
    """-> {"parent_id", "role"} or None (unknown / older than SESSION_DAYS / parent no longer exists)."""
    if not token:
        return None
    with _db() as c:
        row = c.execute("SELECT s.parent_id, s.role, s.created_at FROM sessions s "
                        "JOIN parents p ON p.id = s.parent_id WHERE s.token = ?", (str(token),)).fetchone()
    if not row:
        return None
    created = _parse_utc(row["created_at"])
    if created is None or _utc_now() - created > timedelta(days=SESSION_DAYS):
        return None
    return {"parent_id": row["parent_id"], "role": row["role"]}


def delete_session(token):
    with _db() as c:
        c.execute("DELETE FROM sessions WHERE token = ?", (str(token),))


def unlink_parent(parent_id=None):
    """Family disconnects the parent's phone (a new code can be generated afterwards)."""
    with _db() as c:
        pid = _pid(c, parent_id)
        c.execute("UPDATE parents SET linked = 0, login_pin_hash = NULL WHERE id = ?", (pid,))
        c.execute("DELETE FROM sessions WHERE parent_id = ? AND role = 'parent'", (pid,))
    return regenerate_link_code(pid)


# ===========================================================================
# 9. DEMO DATA  (all fictional)
# ===========================================================================
def reset_db():
    """DANGER: deletes everything."""
    with _db() as c:
        for t in ("chat", "notifications", "checkins", "med_log", "sessions", "medicines", "parents", "families"):
            c.execute(f"DROP TABLE IF EXISTS {t}")
    init_db()


def seed_demo_data():
    """Wipe and fill with a fictional family so the dashboard is never empty."""
    reset_db()
    code = save_registration(
        {"name": "Ayesha", "phone": "03001234567", "password": "demo123"},
        {"name": "Ammi", "phone": "03007654321", "method": "WhatsApp", "checkin_times": ["9:00 AM", "2:00 PM", "8:00 PM"]},
    )
    m1 = add_medicine("Medicine A", "9:00 AM", "Daily", "After breakfast")
    m2 = add_medicine("Medicine B", "2:00 PM", "Daily", "")
    m3 = add_medicine("Medicine C", "8:00 PM", "Daily", "Before sleep")
    update_medicine_status(m1, "Taken")
    c1 = create_checkin("Assalamualaikum Ammi! Aapki subah kaisi guzar rahi hai?")
    save_checkin_response(c1, "Alhamdulillah theek hoon beta", "Answered")
    create_checkin("Ammi, kya aapne lunch kar liya?")
    create_alert("missed_checkin", "Ammi has not responded to the afternoon check-in.", urgent=False)
    # earlier parent messages with different moods, so the ML Insights mood chart has something to show
    for who, text in [("user", "Aaj subah se bohat thakan ho rahi hai"), ("assistant", "Ammi, aaram kijiye, main khayal rakhta hoon."),
                      ("user", "Bachon ki bohat yaad aa rahi hai aur akela hoon"), ("assistant", "Hum sab aap ke saath hain Ammi."),
                      ("user", "Alhamdulillah aaj tabiyat achi hai"), ("assistant", "Yeh sun kar bohat khushi hui!")]:
        save_chat(who, text)
    save_chat("assistant", "Assalamualaikum Ammi! Aapki dawa ka waqt ho gaya hai. Kya aapne dawa le li?")
    save_chat("user", "Haan beta, dawa le li")
    # Backdate the demo chat: the scheduler treats ANY parent message after a check-in as an answer,
    # so a chat line stamped "now" would instantly cancel the unanswered afternoon check-in above.
    with _db() as c:
        c.execute("UPDATE chat SET created_at = ?", ((datetime.now() - timedelta(hours=3)).isoformat(timespec="seconds"),))
    # six earlier days of REAL history so the weekly chart is meaningful on demo day
    pid = get_parent()["id"]
    pattern = [(3, "Taken"), (3, "Taken"), (2, "Taken"), (3, "Taken"), (1, "Taken"), (3, "Taken")]  # (doses taken, ...)
    with _db() as c:
        for back, (n_taken, _) in zip(range(6, 0, -1), pattern):
            day = (datetime.now() - timedelta(days=back)).strftime("%Y-%m-%d")
            for idx, mid in enumerate((m1, m2, m3)):
                c.execute("INSERT OR REPLACE INTO med_log (med_id, parent_id, day, status) VALUES (?,?,?,?)",
                          (mid, pid, day, "Taken" if idx < n_taken else "Not confirmed"))
    return code


init_db()

if __name__ == "__main__":
    import sys

    if "--seed" in sys.argv:
        print("Demo data created. Family link code:", seed_demo_data())
        print("Demo family login -> phone: 03001234567  password: demo123")
    else:
        print("Database ready at", DB_PATH)
        print("Run  python db.py --seed  to fill it with demo data.")