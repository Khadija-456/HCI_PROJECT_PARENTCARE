"""Telegram channel tests - a FAKE Telegram server (no internet, no token needed)."""
import pytest

import db
from member4 import fallback_ai, inbound, state, telegram_bot as tg, voice
from member4.automation import tick
from conftest import at

PARENT_CHAT, FAMILY_CHAT = "1111", "2222"


class FakeTelegram:
    def __init__(self):
        self.calls = []

    def __call__(self, method, params=None, files=None, timeout=15):
        self.calls.append((method, dict(params or {})))
        if method == "getMe":
            return {"username": "parentcare_test_bot"}
        return {}

    def texts_to(self, chat):
        return [p["text"] for m, p in self.calls if m == "sendMessage" and p["chat_id"] == chat]

    def methods(self):
        return [m for m, _ in self.calls]


@pytest.fixture
def fake(monkeypatch):
    from member4.config import cfg
    cfg.family_alerts_app_only = False            # these tests are about pushing alerts to the family phone
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:FAKE")
    f = FakeTelegram()
    monkeypatch.setattr(tg, "_call", f)
    tg._login_fails.clear()
    return f


def msg(chat, text=None, **extra):
    m = {"chat": {"id": int(chat), "type": "private"}, "message_id": 7}
    if text is not None:
        m["text"] = text
    m.update(extra)
    return {"update_id": 1, "message": m}


def link_parent(pid):
    code = db.get_link_code(pid)
    tg.handle_update(msg(PARENT_CHAT, code))


def link_family():
    tg.handle_update(msg(FAMILY_CHAT, "/family 03001234567 pw"))


def test_not_configured_is_harmless(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert tg.configured() is False
    assert tg.send_text("1", "hi") is False
    assert tg.get_updates() is None


def test_parent_links_with_the_six_digit_code(parent, fake):
    link_parent(parent)
    assert tg.parent_chat(parent) == PARENT_CHAT
    assert "Ammi" in fake.texts_to(PARENT_CHAT)[-1]
    assert db.get_parent(parent)["linked"] is True


def test_wrong_code_and_used_code(parent, fake):
    assert tg.handle_update(msg(PARENT_CHAT, "000000")) == "link"
    assert tg.parent_chat(parent) is None
    assert "theek nahi" in fake.texts_to(PARENT_CHAT)[-1]
    code = db.get_link_code(parent)
    tg.handle_update(msg("5555", code))               # first phone uses it
    tg.handle_update(msg("6666", code))               # a second phone cannot
    assert "pehle hi" in fake.texts_to("6666")[-1]
    assert tg.parent_chat(parent) == "5555"


def test_unlinked_chat_never_reaches_the_ai(parent, fake):
    called = []
    out = tg.handle_update(msg("9999", "Haan dawa le li"), ai_fn=lambda t: called.append(t) or "x")
    assert out == "not_linked" and called == []


def test_groups_are_ignored(parent, fake):
    upd = msg(PARENT_CHAT, "hello")
    upd["message"]["chat"]["type"] = "group"
    assert tg.handle_update(upd) == "ignored" and fake.calls == []


def test_parent_text_updates_records_and_reply_arrives_on_telegram(parent, fake):
    db.update_profile(parent, parent={"checkin_times": []})
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    link_parent(parent)
    tick(at(9, 0))
    assert any("Medicine A" in t for t in fake.texts_to(PARENT_CHAT))     # reminder arrived on Telegram
    assert tg.handle_update(msg(PARENT_CHAT, "Haan beta, maine dawa le li hai"), ai_fn=fallback_ai.get_ai_reply) == "text"
    assert db.get_medicines(parent)[0]["status"] == "Taken"
    assert "MashAllah" in fake.texts_to(PARENT_CHAT)[-1]
    assert [r["role"] for r in db.get_chat(parent)].count("user") == 1


def test_family_link_wrong_password_and_password_message_deleted(parent, fake):
    tg.handle_update(msg(FAMILY_CHAT, "/family 03001234567 wrong"))
    assert tg.family_chat(parent) is None and "wrong" in fake.texts_to(FAMILY_CHAT)[-1]
    link_family()
    assert tg.family_chat(parent) == FAMILY_CHAT
    assert "deleteMessage" in fake.methods()


def test_family_login_is_rate_limited(parent, fake):
    for _ in range(5):
        tg.handle_update(msg(FAMILY_CHAT, "/family 03001234567 nope"))
    link_family()                                     # even the right password is refused for now
    assert tg.family_chat(parent) is None
    assert "Too many" in fake.texts_to(FAMILY_CHAT)[-1]


def test_missed_checkin_alert_reaches_family_telegram(parent, fake):
    link_parent(parent); link_family()
    tick(at(9, 0)); tick(at(9, 31)); tick(at(10, 1))
    family = fake.texts_to(FAMILY_CHAT)
    assert any("Attention" in t and "morning check-in" in t for t in family)
    assert any("check-in" in t.lower() or "subah" in t for t in fake.texts_to(PARENT_CHAT))


def test_ai_created_help_alert_is_pushed_to_family_urgent(parent, fake):
    link_parent(parent); link_family()
    db.create_checkin("Ammi, sab theek hai?", parent)
    tg.handle_update(msg(PARENT_CHAT, "Mujhe madad chahiye"), ai_fn=fallback_ai.get_ai_reply)
    family = fake.texts_to(FAMILY_CHAT)
    assert any(t.startswith("URGENT: ") for t in family)
    assert len(db.get_notifications(parent)) == 1


def test_status_command_for_family_only(parent, fake):
    tg.handle_update(msg(PARENT_CHAT, "/status"))
    assert "not linked" in fake.texts_to(PARENT_CHAT)[-1]
    link_family()
    tg.handle_update(msg(FAMILY_CHAT, "/status"))
    assert "Today's Summary" in fake.texts_to(FAMILY_CHAT)[-1]


def test_unlink(parent, fake):
    link_parent(parent)
    tg.handle_update(msg(PARENT_CHAT, "/unlink"))
    assert tg.parent_chat(parent) is None


def test_voice_note_flow(parent, fake, monkeypatch):
    db.update_profile(parent, parent={"checkin_times": []})
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    link_parent(parent); tick(at(9, 0))
    monkeypatch.setattr(tg, "download_file", lambda fid: b"ogg-bytes")
    monkeypatch.setattr(voice, "transcribe", lambda audio, **k: "Haan beta, maine dawa le li hai.")
    out = tg.handle_update(msg(PARENT_CHAT, None, voice={"file_id": "abc", "duration": 3}), ai_fn=fallback_ai.get_ai_reply)
    assert out == "voice"
    assert db.get_medicines(parent)[0]["status"] == "Taken"


def test_voice_without_key_asks_for_text(parent, fake, monkeypatch):
    link_parent(parent)
    monkeypatch.setattr(tg, "download_file", lambda fid: b"ogg-bytes")
    tg.handle_update(msg(PARENT_CHAT, None, voice={"file_id": "abc"}), ai_fn=lambda t: "x")
    assert "likh" in fake.texts_to(PARENT_CHAT)[-1]


def test_database_reset_forgets_old_links(parent, fake):
    import sqlite3
    link_parent(parent)
    tick(at(9, 0))                                    # epoch recorded
    db.reset_db()
    db.save_registration({"name": "B", "phone": "03111111111"},
                         {"name": "Abbu", "phone": "03222222222", "method": "In-app", "checkin_times": []})
    with sqlite3.connect(db.DB_PATH) as c:
        c.execute("UPDATE families SET created_at='2000-01-01T00:00:00'")
    tick(at(9, 1))
    assert state.get_meta(f"tg:parent:{parent}") is None


def test_default_family_alerts_stay_inside_the_app(parent, fake):
    from member4.config import cfg
    cfg.family_alerts_app_only = True             # the default
    link_parent(parent); link_family()
    tick(at(9, 0)); tick(at(10, 1))
    assert len(db.get_notifications(parent)) >= 1                       # dashboard has it
    assert not any("Attention" in t for t in fake.texts_to(FAMILY_CHAT))  # the phone does not
    tg.handle_update(msg(PARENT_CHAT, "Mujhe madad chahiye"), ai_fn=fallback_ai.get_ai_reply)
    assert not any(t.startswith("URGENT") for t in fake.texts_to(FAMILY_CHAT))
    assert any(n["urgent"] for n in db.get_notifications(parent))
