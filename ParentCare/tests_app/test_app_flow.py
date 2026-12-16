"""End-to-end test of the integrated app with Streamlit's AppTest (two 'phones' sharing one database).
No API key needed: the AI uses its keyword backup, so this also proves the app works offline."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["PARENTCARE_DB"] = os.path.join(tempfile.mkdtemp(prefix="apptest_"), "t.db")
os.environ.pop("GROQ_API_KEY", None)
os.environ["M4_TICK_SECONDS"] = "3600"          # keep the background scheduler quiet during the test
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import db  # noqa: E402

APP = str(ROOT / "app.py")


def fresh(**state):
    at = AppTest.from_file(APP, default_timeout=40)
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def go(at):
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click()
    return go(at)


def fill(at, label, value, nth=0):
    [t for t in at.text_input if t.label == label][nth].set_value(value)


@pytest.fixture(scope="module", autouse=True)
def clean_db():
    db.reset_db()
    yield


def test_1_family_registers_and_gets_code():
    at = fresh(app_language="English", role="family_auth")
    fill(at, "Your name", "Ayesha"); fill(at, "Your phone number", "03001112222", nth=1)
    fill(at, "Choose a password (at least 6 characters)", "secret1")
    fill(at, "Parent's name", "Ammi"); fill(at, "Parent's phone number", "03003334444")
    at.checkbox[0].check()
    click(at, "Create account & generate code")
    assert at.session_state.role == "child_code"
    code = db.get_link_code(at.session_state.pid)
    assert code and len(code) == 6
    pytest.code = code
    pytest.pid = at.session_state.pid


def test_2_registration_needs_consent_and_unique_phone():
    at = fresh(app_language="English", role="family_auth")
    fill(at, "Your name", "X"); fill(at, "Your phone number", "03005556666", nth=1)
    fill(at, "Choose a password (at least 6 characters)", "secret1")
    fill(at, "Parent's name", "Abu")
    click(at, "Create account & generate code")
    assert any("agrees" in e.value for e in at.error)          # no consent -> blocked
    at.checkbox[0].check()
    fill(at, "Your phone number", "03001112222", nth=1)         # already registered
    click(at, "Create account & generate code")
    assert any("already exists" in e.value for e in at.error)


def test_3_family_adds_medicine_and_dashboard_renders():
    pid = pytest.pid
    at = fresh(app_language="English", role="child", pid=pid, token=db.create_session(pid, "family"), page="Medicines")
    fill(at, "Medicine name", "Metformin 500 mg")
    click(at, "Add medicine")
    assert [m["name"] for m in db.get_medicines(pid)] == ["Metformin 500 mg"]
    at.session_state.page = "Dashboard"
    go(at)
    assert any("Daily summary" in m.value for m in at.markdown)


def test_4_parent_links_once_and_code_cannot_be_reused():
    at = fresh(app_language="English", role="parent_link")
    fill(at, "Enter the 6-digit code", "000000")
    click(at, "Verify code & connect")
    assert any("not correct" in e.value for e in at.error)
    fill(at, "Enter the 6-digit code", pytest.code)
    click(at, "Verify code & connect")
    assert at.session_state.role == "parent" and at.session_state.pid == pytest.pid
    again = fresh(app_language="English", role="parent_link")
    fill(again, "Enter the 6-digit code", pytest.code)
    click(again, "Verify code & connect")
    assert any("already been used" in e.value for e in again.error)


def test_5_parent_confirms_medicine_and_family_sees_it():
    pid = pytest.pid
    at = fresh(app_language="English", role="parent", pid=pid, token=db.create_session(pid, "parent"))
    med = db.get_medicines(pid)[0]
    click(at, f"I took {med['name']} ({med['time']})")
    assert db.get_medicines(pid)[0]["status"] == "Taken"


def test_6_unwell_and_help_reach_the_family_dashboard():
    pid = pytest.pid
    at = fresh(app_language="English", role="parent", pid=pid, token=db.create_session(pid, "parent"))
    click(at, "I am not feeling well")
    click(at, "I need help")
    notes = db.get_notifications(pid)
    assert {n["type"] for n in notes} >= {"feeling_unwell", "help_requested"}
    assert any(n["urgent"] for n in notes if n["type"] == "help_requested")
    fam = fresh(app_language="English", role="child", pid=pid, token=db.create_session(pid, "family"), page="Dashboard")
    assert any("Urgent: please call" in m.value for m in fam.markdown)


def test_7_all_family_pages_render():
    pid = pytest.pid
    for page in ["Dashboard", "Medicines", "Check-in History", "Notifications", "Parent Chat", "Parent Profile", "Demo Tools"]:
        fresh(app_language="English", role="child", pid=pid, token=db.create_session(pid, "family"), page=page)


def test_8_demo_silence_ladder_through_the_ui():
    pid = pytest.pid
    at = fresh(app_language="English", role="child", pid=pid, token=db.create_session(pid, "family"), page="Demo Tools")
    click(at, "Send a check-in now")
    n_before = len(db.get_notifications(pid))
    click(at, "⏩ +31 min")
    assert any("follow-up" in m["content"].lower() or "aap theek hain" in m["content"].lower()
               for m in db.get_chat(pid) if m["role"] == "assistant")
    click(at, "⏩ +61 min")
    assert any(n["type"] == "missed_checkin" for n in db.get_notifications(pid))
    assert len(db.get_notifications(pid)) > n_before


def test_9_logged_out_session_is_rejected():
    pid = pytest.pid
    tok = db.create_session(pid, "family")
    db.delete_session(tok)
    assert db.get_session(tok) is None
