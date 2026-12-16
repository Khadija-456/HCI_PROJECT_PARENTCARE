import sqlite3
from datetime import datetime, timedelta

import pytest

import db
from member4 import automation, fallback_ai, inbound, state, voice, whatsapp
from member4.automation import tick
from member4.config import cfg
from conftest import alerts, at, bot_messages


def no_checkins(pid):
    """Move the check-in times away so a test can look at medicines only."""
    db.update_profile(pid, parent={"checkin_times": []})


# ----------------------------------------------------------------- helpers
def test_parse_clock_many_formats():
    for text in ("9:00 AM", "9 am", "09:00", "9:00AM", "9.00 am", "9:00 a.m."):
        t = state.parse_clock(text)
        assert (t.hour, t.minute) == (9, 0), text
    assert state.parse_clock("8:30 PM").hour == 20
    assert state.parse_clock("nonsense") is None


def test_runs_today():
    assert state.runs_today("Daily", 2)
    assert state.runs_today("Monthly", 2)
    assert state.runs_today("Mon, Wed", 2)
    assert not state.runs_today("Mon, Wed", 3)


def test_same_phone():
    assert state.same_phone("03007654321", "923007654321")
    assert not state.same_phone("03007654321", "923001111111")


# --------------------------------------------------------------- medicines
def test_reminder_sent_once_and_only_when_due(parent):
    no_checkins(parent)
    db.add_medicine("Medicine A", "9:00 AM", "Daily", "After breakfast")
    assert tick(at(8, 59)) == []
    acts = tick(at(9, 0))
    assert len(acts) == 1 and "Medicine A" in acts[0]
    assert tick(at(9, 1)) == []                      # no duplicate
    msgs = bot_messages(parent)
    assert len(msgs) == 1 and "Medicine A" in msgs[0] and "After breakfast" in msgs[0]
    assert "Ammi" in msgs[0]


def test_late_start_inside_grace_sends_outside_does_not(parent):
    no_checkins(parent)
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    db.add_medicine("Medicine B", "10:00 AM", "Daily")
    assert any("Medicine A" in a for a in tick(at(9, 10)))   # app started 10 min late
    late = tick(at(10, 40))                                  # 40 min late for B: stay quiet, do not spam
    assert not any("medicine reminder" in a for a in late)


def test_already_taken_gets_no_reminder(parent):
    no_checkins(parent)
    mid = db.add_medicine("Medicine A", "9:00 AM", "Daily")
    db.update_medicine_status(mid, "Taken")
    assert tick(at(9, 0)) == []


def test_confirmed_medicine_gets_no_followup_or_alert(parent):
    no_checkins(parent)
    mid = db.add_medicine("Medicine A", "9:00 AM", "Daily")
    tick(at(9, 0))
    db.update_medicine_status(mid, "taken")
    assert tick(at(9, 25)) == [] and tick(at(10, 0)) == []
    assert alerts(parent) == []


def test_medicine_ladder_followup_then_not_confirmed_once(parent):
    no_checkins(parent)
    mid = db.add_medicine("Medicine A", "9:00 AM", "Daily")
    tick(at(9, 0))
    assert tick(at(9, 19)) == []
    assert any("follow-up" in a for a in tick(at(9, 21)))
    assert alerts(parent) == []
    assert any("NOT CONFIRMED" in a for a in tick(at(9, 46)))
    assert db.get_medicines(parent)[0]["status"] == "Not confirmed"
    a = alerts(parent, "medicine_unconfirmed")
    assert len(a) == 1 and not a[0]["urgent"]
    assert tick(at(9, 55)) == [] and len(alerts(parent)) == 1   # never twice


def test_very_late_skips_the_gentle_step(parent):
    no_checkins(parent)
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    tick(at(9, 0))
    acts = tick(at(10, 30))
    assert len(acts) == 1 and "NOT CONFIRMED" in acts[0]
    assert len(bot_messages(parent)) == 1            # only the reminder, no follow-up after the alert


def test_stale_yesterday_status_is_reset(parent):
    mid = db.add_medicine("Medicine A", "9:00 AM", "Daily")
    db.update_medicine_status(mid, "Taken")
    yesterday = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    with sqlite3.connect(db.DB_PATH) as c:
        c.execute("UPDATE medicines SET updated_at=? WHERE id=?", (yesterday, mid))
    tick(at(0, 5))
    assert db.get_medicines(parent)[0]["status"] == "Pending"


def test_weekday_schedule_respected(parent):
    no_checkins(parent)
    today = datetime.now().strftime("%a")
    other = (datetime.now() + timedelta(days=1)).strftime("%a")
    db.add_medicine("Today med", "9:00 AM", today)
    db.add_medicine("Other day med", "9:00 AM", other)
    acts = tick(at(9, 0))
    assert len(acts) == 1 and "Today med" in acts[0]


# ---------------------------------------------------------------- check-ins
def test_checkin_sent_with_right_greeting(parent):
    assert any("check-in sent: 9:00 AM" in a for a in tick(at(9, 0)))
    assert "subah" in bot_messages(parent)[0]
    assert len(db.get_checkins(parent)) == 1
    assert tick(at(9, 2)) == []                      # not sent twice
    tick(at(14, 0))
    assert "lunch" in bot_messages(parent)[-1]


def test_checkin_waits_when_medicine_due_same_minute(parent):
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    a1 = tick(at(9, 0))
    assert len(a1) == 1 and "medicine reminder" in a1[0]
    a2 = tick(at(9, 2))
    assert len(a2) == 1 and "check-in sent" in a2[0]


def test_missed_checkin_ladder(parent):
    tick(at(9, 0))
    assert tick(at(9, 29)) == []
    assert any("follow-up" in a for a in tick(at(9, 31)))
    assert alerts(parent) == []                      # one silence is NOT an emergency
    assert any("FAMILY ALERT" in a for a in tick(at(10, 1)))
    a = alerts(parent, "missed_checkin")
    assert len(a) == 1 and not a[0]["urgent"] and "contact" in a[0]["text"].lower()
    assert "morning" in a[0]["text"]
    assert tick(at(10, 20)) == [] and len(alerts(parent)) == 1
    assert db.get_checkins(parent)[0]["status"] == "Unanswered"   # stays honest on the dashboard


def test_answer_stops_the_ladder(parent):
    tick(at(9, 0))
    cid = db.get_checkins(parent)[0]["id"]
    db.save_checkin_response(cid, "Alhamdulillah theek hoon", "Answered")
    assert tick(at(9, 40)) == [] and tick(at(10, 30)) == []
    assert alerts(parent) == []


def test_late_answer_tells_family_good_news_once(parent):
    tick(at(9, 0)); tick(at(10, 1))
    cid = db.get_checkins(parent)[0]["id"]
    db.save_checkin_response(cid, "so rahi thi beta", "Answered")
    acts = tick(at(10, 30))
    assert any("answered late" in a for a in acts)
    assert len(alerts(parent, "checkin_recovered")) == 1
    assert tick(at(10, 40)) == []


def test_any_message_from_parent_counts_as_answer(parent):
    """Parent only replied about her medicine - the check-in must not raise a false alarm."""
    tick(at(9, 0))
    db.save_chat("user", "Haan beta dawa le li", parent)
    # fake the chat time to 9:10 so it sits between the check-in and 'now'
    with sqlite3.connect(db.DB_PATH) as c:
        c.execute("UPDATE chat SET created_at=?", (at(9, 10).isoformat(timespec="seconds"),))
    acts = tick(at(9, 35))
    assert any("counted as answered" in a for a in acts)
    assert db.get_checkins(parent)[0]["status"] == "Answered"
    assert alerts(parent) == []


def test_three_missed_checkins_one_urgent_but_calm_alert(parent):
    for h in (9, 14, 20):
        tick(at(h, 0))                               # check-in sent
        tick(at(h, 31))                              # gentle follow-up
        tick(at(h, 0) + timedelta(minutes=61))       # family alert
    assert len(alerts(parent, "missed_checkin")) == 3
    many = alerts(parent, "many_missed_checkins")
    assert len(many) == 1 and many[0]["urgent"]
    assert "may be nothing" in many[0]["text"]


# ------------------------------------------------------ AI hand-over (Member 3)
def test_parent_says_later_then_gentle_retry_and_alert_is_held(parent):
    no_checkins(parent)
    mid = db.add_medicine("Medicine A", "9:00 AM", "Daily")
    cid = db.create_checkin("Ammi, sab theek hai?", parent)
    tick(at(9, 0))
    result = {"intent": "medicine_later", "medicine_status": "later", "checkin_status": "needs_followup",
              "needs_followup": True, "alert_family": False, "alert_reason": None, "reply": "Theek hai"}
    db.apply_ai_result(result, "Khane ke baad lungi", med_id=mid, checkin_id=cid)
    tick(at(9, 5))                                   # first noticed
    assert tick(at(9, 34)) == []
    assert any("asked again" in a for a in tick(at(9, 36)))
    assert "dawa" in bot_messages(parent)[-1]
    assert db.get_followup_checkins(parent) == []    # flag cleared
    assert tick(at(9, 50)) == []                     # alert deadline pushed back by the retry
    assert any("NOT CONFIRMED" in a for a in tick(at(10, 25)))


def test_unwell_followup_asks_how_they_feel(parent):
    no_checkins(parent)
    cid = db.create_checkin("Ammi, sab theek hai?", parent)
    result = fallback_ai.analyse("Meri tabiyat theek nahi hai")
    db.apply_ai_result(result, "Meri tabiyat theek nahi hai", checkin_id=cid)
    tick(at(9, 0)); tick(at(9, 31))
    assert "tabiyat" in bot_messages(parent)[-1]
    assert len(alerts(parent, "feeling_unwell")) == 1   # family was told by apply_ai_result


# -------------------------------------------------------------- robustness
def test_database_reset_clears_our_memory(parent):
    tick(at(9, 0))
    assert tick(at(9, 1)) == []
    db.reset_db()
    db.save_registration({"name": "B", "phone": "03111111111"},
                         {"name": "Abbu", "phone": "03222222222", "method": "In-app", "checkin_times": ["9:00 AM"]})
    # same creation second is possible in a test, so force a different epoch like a real reseed would
    with sqlite3.connect(db.DB_PATH) as c:
        c.execute("UPDATE families SET created_at='2000-01-01T00:00:00'")
    assert any("check-in sent" in a for a in tick(at(9, 3)))


def test_failed_send_is_retried_next_tick(parent, monkeypatch):
    no_checkins(parent)
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    real = automation.messaging.send_to_parent
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("network down")
        return real(*a, **k)

    monkeypatch.setattr(automation.messaging, "send_to_parent", flaky)
    tick(at(9, 0))                                   # fails, must not crash
    assert any("medicine reminder" in a for a in tick(at(9, 1)))


def test_listeners_and_push_hooks(parent):
    seen, pushed = [], []
    from member4 import messaging
    from member4.config import cfg
    cfg.family_alerts_app_only = False
    messaging.listeners.append(lambda d, p, t: seen.append(d))
    messaging.family_push_hooks.append(lambda fam, par, typ, txt, urg: pushed.append((fam["name"], typ)))
    tick(at(9, 0)); tick(at(10, 1))
    assert "parent" in seen and "family" in seen
    assert ("Ayesha", "missed_checkin") in pushed


def test_two_parents_are_independent(parent):
    db.save_registration({"name": "C", "phone": "03333333333"},
                         {"name": "Abbu", "phone": "03444444444", "method": "In-app", "checkin_times": ["9:00 AM"]})
    acts = tick(at(9, 0))
    assert sum("check-in sent" in a for a in acts) == 2


# --------------------------------------------------------- stand-in AI + inbound
@pytest.mark.parametrize("text,intent", [
    ("Haan, dawa le li", "medicine_taken"),
    ("Ji beta, kha li hai", "medicine_taken"),
    ("Abhi nahi li", "medicine_not_taken"),
    ("Thori dair baad lungi", "medicine_later"),
    ("Khane ke baad lungi", "medicine_later"),
    ("Aaj nahi leni", "medicine_skipped"),
    ("Main theek hoon", "wellbeing_ok"),
    ("Tabiyat theek nahi hai", "feeling_unwell"),
    ("Mujhe madad chahiye", "help_requested"),
    ("Nashta kar liya", "meal_confirmed"),
    ("Aaj mausam bohat acha hai", "general_conversation"),
    ("Hmm, acha", "unclear"),
    ("Dawa shayad le li thi", "unclear"),
    ("ہاں بیٹا دوا لے لی", "medicine_taken"),
])
def test_standin_ai_matches_the_agreed_test_table(text, intent):
    assert fallback_ai.analyse(text)["intent"] == intent


def test_inbound_text_updates_records_and_ignores_strangers(parent):
    no_checkins(parent)
    mid = db.add_medicine("Medicine A", "9:00 AM", "Daily")
    tick(at(9, 0))
    out = inbound.handle_inbound("923007654321", text="Haan beta, maine dawa le li hai", ai_fn=fallback_ai.get_ai_reply)
    assert out["handled"] and "MashAllah" in out["reply"]
    assert db.get_medicines(parent)[0]["status"] == "Taken"
    users = [r for r in db.get_chat(parent) if r["role"] == "user"]
    assert len(users) == 1                           # saved exactly once
    stranger = inbound.handle_inbound("923009999999", text="hello", ai_fn=fallback_ai.get_ai_reply)
    assert stranger["handled"] is False


def test_inbound_saves_chat_when_ai_function_does_not(parent):
    out = inbound.handle_inbound("03007654321", text="Aaj dhoop acchi hai", ai_fn=lambda t: "Ji bilkul")
    assert out["reply"] == "Ji bilkul"
    chat = db.get_chat(parent)
    assert [r["role"] for r in chat][-2:] == ["user", "assistant"]


def test_inbound_ai_crash_gives_safe_reply(parent):
    def broken(text):
        raise RuntimeError("API down")
    out = inbound.handle_inbound("03007654321", text="salam", ai_fn=broken)
    assert out["handled"] and out["reply"]


def test_voice_note_flow_with_fake_transcription(parent, monkeypatch):
    no_checkins(parent)
    db.add_medicine("Medicine A", "9:00 AM", "Daily")
    tick(at(9, 0))
    monkeypatch.setattr(voice, "transcribe", lambda audio, **k: "Haan beta, maine dawa le li hai.")
    out = inbound.handle_inbound("03007654321", audio=b"fake-ogg", ai_fn=fallback_ai.get_ai_reply)
    assert out["transcript"].startswith("Haan beta")
    assert db.get_medicines(parent)[0]["status"] == "Taken"


def test_voice_without_key_fails_soft(parent):
    assert voice.transcribe(b"abc") is None
    res = voice.process_voice_message(b"abc", lambda t: "x")
    assert res["ok"] is False and "likh" in res["reply"]
    out = inbound.handle_inbound("03007654321", audio=b"abc", ai_fn=lambda t: "x")
    assert out["handled"] and "likh" in out["reply"]


def test_whatsapp_unconfigured_is_harmless():
    assert whatsapp.configured() is False
    assert whatsapp.send_text("0300", "hi") is False
    assert whatsapp.normalize_phone("03007654321") == "923007654321"
    assert whatsapp.normalize_phone("+92 300 7654321") == "923007654321"


def test_webhook_verification_and_payload(parent, monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "sekrit")
    from member4 import webhook
    monkeypatch.setattr(inbound, "load_ai_fn", lambda: fallback_ai.get_ai_reply)
    client = TestClient(webhook.app)
    assert client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "sekrit",
                                          "hub.challenge": "12345"}).text == "12345"
    assert client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "bad",
                                          "hub.challenge": "1"}).status_code == 403
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "923007654321", "type": "text", "text": {"body": "Main theek hoon"}}]}}]}]}
    assert client.post("/webhook", json=payload).json() == {"ok": True}
    assert any(r["content"] == "Main theek hoon" for r in db.get_chat(parent))


def test_app_only_default_blocks_push_hooks(parent):
    pushed = []
    from member4 import messaging
    messaging.family_push_hooks.append(lambda *a: pushed.append(a))
    tick(at(9, 0)); tick(at(10, 1))
    assert alerts(parent, "missed_checkin") and pushed == []
