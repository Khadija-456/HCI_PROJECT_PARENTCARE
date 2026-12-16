"""Runtime side: loads the trained models and turns database rows into predictions."""
import json
import os
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

from . import synth, train

ART = train.ART
_cache = {}


def ensure_trained():
    if not all(os.path.exists(os.path.join(ART, f)) for f in ("risk_model.joblib", "mood_model.joblib", "anomaly_model.joblib", "metrics.json")):
        train.run()


def _load(name):
    ensure_trained()
    if name not in _cache:
        _cache[name] = joblib.load(os.path.join(ART, name + ".joblib"))
    return _cache[name]


def metrics():
    ensure_trained()
    with open(os.path.join(ART, "metrics.json")) as f:
        return json.load(f)


# ------------------------------------------------------------------ mood
def predict_mood(text):
    """-> (label, {label: prob}, score in [-1, 1])"""
    m = _load("mood_model")
    probs = dict(zip(m.classes_, m.predict_proba([text or ""])[0]))
    label = max(probs, key=probs.get)
    score = sum(synth.MOOD_SCORE[k] * v for k, v in probs.items())
    return label, probs, float(score)


def mood_trend(chat_rows, last=30):
    """Mood score for each of the parent's most recent messages (chat rows have no timestamps)."""
    msgs = [r["content"] for r in chat_rows if r.get("role") == "user"][-last:]
    out = []
    for i, t in enumerate(msgs, 1):
        lab, probs, sc = predict_mood(t)
        out.append(dict(n=i, text=t, mood=lab, score=round(sc, 3), conf=round(float(max(probs.values())), 3)))
    return pd.DataFrame(out)


# ------------------------------------------------------------------ missed-dose risk
def _hour_of(time_text):
    try:
        from member4 import state as m4
        c = m4.parse_clock(time_text)
        return c.hour if c else 8
    except Exception:
        return 8


def features_for(med, meds_sorted, idx, weekly, mood_score, avg_delay):
    hour = _hour_of(med["time"])
    slot = 0 if hour < 12 else 1 if hour < 17 else 2
    dow = datetime.now().weekday()
    prev = 1
    if idx > 0:
        prev = 0 if meds_sorted[idx - 1]["status"] in ("Skipped", "Not confirmed") else 1
    pcts = [w["pct"] for w in weekly[-4:-1] if w["pct"] is not None]   # the 3 days BEFORE today
    rate3 = (sum(pcts) / len(pcts) / 100) if pcts else 0.8
    return dict(hour=hour, dow=dow, is_weekend=int(dow >= 5), med_slot=slot, prev_dose_taken=prev,
                taken_rate_3d=rate3, avg_delay_3d=avg_delay, mood_prev_day=mood_score, reminders_sent=1)


def risk_with_reasons(feats, top=3):
    """Probability of a missed dose + the features pushing it up (occlusion: swap each feature for
    its training median and see how much the risk drops)."""
    model = _load("risk_model")
    med = metrics()["risk"]["baseline"]["feature_medians"]
    x = pd.DataFrame([feats])[synth.FEATURES]
    p = float(model.predict_proba(x)[0, 1])
    effects = []
    for f in synth.FEATURES:
        x2 = x.copy(); x2[f] = med[f]
        effects.append((f, p - float(model.predict_proba(x2)[0, 1])))
    effects.sort(key=lambda t: -t[1])
    reasons = [dict(feature=synth.FEATURE_LABELS[f], value=feats[f], effect=round(d * 100, 1)) for f, d in effects[:top] if d > 0.01]
    return p, reasons


def risk_table(meds, weekly, mood_score=0.3, avg_delay=15.0):
    ms = sorted(meds, key=lambda m: _hour_of(m["time"]))
    rows = []
    for i, m in enumerate(ms):
        p, why = risk_with_reasons(features_for(m, ms, i, weekly, mood_score, avg_delay))
        rows.append(dict(medicine=m["name"], time=m["time"], status=m["status"], risk=round(p * 100), reasons=why))
    return rows


def what_if(base_feats, **changes):
    f = dict(base_feats); f.update(changes)
    f["is_weekend"] = int(f["dow"] >= 5)
    return risk_with_reasons(f)


# ------------------------------------------------------------------ anomalies
def anomaly_scan(inject=False):
    """Scores a 45-day routine stream. inject=True adds a gradual decline from day 33."""
    iso = _load("anomaly_model")
    cols = metrics()["anomaly"]["cols"]
    d = synth.make_daily_series(45, seed=21, inject_from=33 if inject else None)
    d["anomaly_score"] = -iso.decision_function(d[cols])      # higher = more unusual
    d["flag"] = iso.predict(d[cols]) == -1
    return d
