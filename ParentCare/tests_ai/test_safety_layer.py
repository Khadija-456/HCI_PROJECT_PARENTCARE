"""Tests for the safety layer in ai_agent.py. A fake Groq client stands in for the real API (no key needed)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_agent  # noqa: E402


def fake_client(payload=None, boom=False):
    def create(**kwargs):
        if boom:
            raise RuntimeError("API down")
        content = payload if isinstance(payload, str) else json.dumps(payload)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def run(monkeypatch, text, payload=None, boom=False):
    monkeypatch.setattr(ai_agent, "_get_client", lambda: fake_client(payload, boom))
    return ai_agent.understand_message(text)


def test_red_flag_skips_the_llm_and_is_urgent(monkeypatch):
    monkeypatch.setattr(ai_agent, "_get_client", lambda: (_ for _ in ()).throw(AssertionError("LLM must not be called")))
    r = ai_agent.understand_message("Mere seene mein dard ho raha hai")
    assert r["intent"] == "help_requested" and r["alert_family"] and "1122" in r["reply"]
    assert "URGENT" in r["alert_reason"]


def test_red_flag_urdu_script_gets_urdu_reply(monkeypatch):
    r = ai_agent.understand_message("مجھے سانس نہیں آ رہی")
    assert r["intent"] == "help_requested" and any("\u0600" <= ch <= "\u06ff" for ch in r["reply"])


def test_api_failure_falls_back_to_keywords_and_still_alerts(monkeypatch):
    r = run(monkeypatch, "Mujhe madad chahiye", boom=True)
    assert r["intent"] == "help_requested" and r["alert_family"] and r["source"] == "keyword_fallback"


def test_api_failure_never_marks_taken_when_unsure(monkeypatch):
    r = run(monkeypatch, "Dawa shayad le li thi", boom=True)
    assert r["medicine_status"] is None


def test_llm_saying_taken_for_an_uncertain_message_is_overruled(monkeypatch):
    r = run(monkeypatch, "Dawa shayad le li thi", {"intent": "medicine_taken", "reply": "Shabash!"})
    assert r["intent"] == "unclear" and r["medicine_status"] is None


def test_llm_missing_a_call_for_help_is_overruled(monkeypatch):
    r = run(monkeypatch, "Mujhe madad chahiye", {"intent": "wellbeing_ok", "reply": "Acha"})
    assert r["alert_family"] and r["intent"] == "help_requested"


def test_good_llm_answer_is_kept(monkeypatch):
    r = run(monkeypatch, "Haan beta, dawa le li", {"intent": "medicine_taken", "reply": "Shabash Ammi!"})
    assert r["intent"] == "medicine_taken" and r["medicine_status"] == "taken" and r["reply"] == "Shabash Ammi!"
    assert r["source"] == "llm"


def test_llm_garbage_text_falls_back(monkeypatch):
    r = run(monkeypatch, "Main theek hoon", "not json at all")
    assert r["intent"] == "wellbeing_ok" and r["source"] == "keyword_fallback"
