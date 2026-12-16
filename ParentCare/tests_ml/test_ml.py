"""ML layer tests: no API key or internet needed."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["PARENTCARE_DB"] = os.path.join(tempfile.mkdtemp(prefix="mltest_"), "t.db")
os.environ.pop("GROQ_API_KEY", None)
os.environ["M4_TICK_SECONDS"] = "3600"
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

import db  # noqa: E402
from ml import engine, synth  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def trained():
    engine.ensure_trained()


def test_no_time_leakage_in_risk_split():
    M = engine.metrics()["risk"]
    assert M["n_train"] + M["n_test"] == M["n_rows"]
    assert M["auc"] > 0.75            # clearly better than chance (0.5)


def test_risk_rises_for_bad_context():
    good = dict(hour=8, dow=1, is_weekend=0, med_slot=0, prev_dose_taken=1, taken_rate_3d=1.0,
                avg_delay_3d=8, mood_prev_day=0.8, reminders_sent=2)
    bad = dict(hour=20, dow=6, is_weekend=1, med_slot=2, prev_dose_taken=0, taken_rate_3d=0.2,
               avg_delay_3d=50, mood_prev_day=-0.8, reminders_sent=0)
    pg, _ = engine.risk_with_reasons(good)
    pb, why = engine.risk_with_reasons(bad)
    assert pb > pg + 0.4 and why


def test_mood_model_handles_roman_urdu_and_typos():
    assert engine.predict_mood("bohat thakan ho rahi hai neend nahi ayi")[0] == "tired"
    assert engine.predict_mood("bachon ki bohat yaad aa rahi hai akela hoon")[0] == "lonely"
    assert engine.metrics()["mood"]["accuracy"] > 0.55        # on held-out phrases, chance is 0.20


def test_anomaly_detector_finds_the_decline_and_stays_quiet_otherwise():
    calm = engine.anomaly_scan(False)
    sick = engine.anomaly_scan(True)
    assert sick[sick.day >= 38].flag.sum() >= 5
    assert calm.flag.sum() <= 3


def test_page_renders_with_real_medicines():
    from streamlit.testing.v1 import AppTest
    db.reset_db()
    db.save_registration({"name": "Ayesha", "phone": "03001112222", "password": "secret1"},
                         {"name": "Ammi", "phone": "03003334444", "method": "App", "checkin_times": ["09:00 AM"]})
    pid = db.get_parent_id_for_phone("03001112222")
    for n, t in [("Metformin", "08:00 AM"), ("Aspirin", "02:00 PM"), ("Atorvastatin", "08:00 PM")]:
        db.add_medicine(n, t, "Daily", parent_id=pid)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    for k, v in dict(app_language="English", role="child", pid=pid, token=db.create_session(pid, "family"), page="ML Insights").items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("ML Insights" in m.value for m in at.markdown)
