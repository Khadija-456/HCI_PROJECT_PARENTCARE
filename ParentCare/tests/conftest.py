"""Test setup: use a throw-away database so tests never touch the team's real parentcare.db."""
import os
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="m4test_")
os.environ["PARENTCARE_DB"] = os.path.join(_tmp, "test.db")
os.environ.pop("GROQ_API_KEY", None)
os.environ.pop("WHATSAPP_TOKEN", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

import db  # noqa: E402
from member4 import messaging, state  # noqa: E402
from member4.config import Config, cfg  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_cfg():
    """Every test starts with the default numbers."""
    for k, v in vars(Config()).items():
        setattr(cfg, k, v)
    messaging.listeners.clear()
    messaging.family_push_hooks.clear()
    yield


@pytest.fixture
def parent():
    """A fictional family: Ayesha + Ammi, empty medicine list, three check-in times."""
    db.reset_db()
    state.init_state()
    state.wipe_state()
    db.save_registration(
        {"name": "Ayesha", "phone": "03001234567", "password": "pw"},
        {"name": "Ammi", "phone": "03007654321", "method": "In-app",
         "checkin_times": ["9:00 AM", "2:00 PM", "8:00 PM"]},
    )
    return db.get_parent()["id"]


def at(h, m=0):
    """Today at h:m  (fake clock for tick)."""
    from datetime import datetime
    return datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)


def bot_messages(pid):
    return [r["content"] for r in db.get_chat(pid) if r["role"] == "assistant"]


def alerts(pid, kind=None):
    return [n for n in db.get_notifications(pid) if kind is None or n["type"] == kind]
