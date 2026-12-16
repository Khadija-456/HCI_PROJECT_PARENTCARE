"""Technical version of the ML Insights page (scores, ROC, confusion matrices). Not shown in the app; kept for the viva / report."""
import altair as alt
import pandas as pd
import streamlit as st

from . import engine, synth

GREEN, AMBER, RED, BLUE = "#10b981", "#f59e0b", "#ef4444", "#3b82f6"


def _risk_color(r):
    return RED if r >= 60 else AMBER if r >= 35 else GREEN


def render(db, pid, pname, header, md):
    header("MACHINE LEARNING", "ML Insights",
           f"Models that learn {pname}'s routine: who might miss a dose, when the routine drifts, and how the mood is changing.")
    with st.spinner("Loading models (first run trains them, about 20 seconds)..."):
        M = engine.metrics()
    R, MO, AN = M["risk"], M["mood"], M["anomaly"]

    c = st.columns(4, gap="medium")
    c[0].metric("Risk model", R["best_model"], f"AUC {R['auc']}")
    c[1].metric("Missed-dose F1", R["f1"], f"recall {R['recall']}")
    c[2].metric("Mood classifier", f"{MO['accuracy']:.0%}", "on unseen sentences (chance 20%)")
    c[3].metric("Anomaly detector", f"{AN['detected_in_decline']}/{AN['decline_days']}", f"{AN['false_alarms_normal_days']} false alarm(s)")
    st.write("")

    t1, t2, t3, t4 = st.tabs(["Missed-dose risk", "Routine anomalies", "Mood from messages", "How it was built"])

    # ------------------------------------------------------------ 1. risk
    with t1:
        meds = db.get_medicines(pid)
        weekly = db.get_weekly_adherence(pid, meds=meds)
        mood_score = 0.3
        try:
            tr_ = engine.mood_trend(db.get_chat(pid, 40), last=8)
            if len(tr_):
                mood_score = float(tr_["score"].mean())
        except Exception:
            pass
        st.subheader("Today's doses, ranked by predicted risk of being missed")
        if not meds:
            st.info("Add a medicine first and its risk will appear here.")
        else:
            rows = engine.risk_table(meds, weekly, mood_score)
            df = pd.DataFrame([dict(Medicine=r["medicine"], Time=r["time"], Risk=r["risk"]) for r in rows])
            chart = alt.Chart(df).mark_bar(cornerRadiusEnd=6).encode(
                x=alt.X("Risk:Q", scale=alt.Scale(domain=[0, 100]), title="Predicted chance of a miss (%)"),
                y=alt.Y("Medicine:N", sort="-x", title=None),
                color=alt.Color("Risk:Q", scale=alt.Scale(domain=[0, 35, 60, 100], range=[GREEN, GREEN, AMBER, RED]), legend=None),
                tooltip=["Medicine", "Time", "Risk"]).properties(height=max(120, 46 * len(df)))
            st.altair_chart(chart, use_container_width=True)
            for r in rows:
                why = " · ".join(f"{w['feature']} (+{w['effect']} pts)" for w in r["reasons"]) or "nothing unusual stands out"
                md(f'<div class="row-sub"><b>{r["medicine"]}</b> at {r["time"]}: <b>{r["risk"]}%</b> risk. Main drivers: {why}</div>')
            st.caption("Drivers come from occlusion: each feature is replaced by its typical value and we measure how far the risk drops.")

        st.subheader("What-if simulator")
        a, b, cc = st.columns(3)
        hour = a.select_slider("Dose time", [8, 14, 20], 20, format_func=lambda h: f"{h}:00")
        dow = b.selectbox("Day", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], 5)
        rate = cc.slider("Adherence last 3 days", 0.0, 1.0, 0.6)
        d, e, f_ = st.columns(3)
        prev = d.radio("Previous dose", ["Taken", "Missed"], horizontal=True)
        mood = e.slider("Yesterday's mood", -1.0, 1.0, -0.2)
        rem = f_.radio("Reminders sent", [0, 1, 2], index=1, horizontal=True)
        base = dict(hour=hour, dow=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].index(dow), is_weekend=0,
                    med_slot={8: 0, 14: 1, 20: 2}[hour], prev_dose_taken=int(prev == "Taken"), taken_rate_3d=rate,
                    avg_delay_3d=15 + 25 * (1 - rate), mood_prev_day=mood, reminders_sent=rem)
        base["is_weekend"] = int(base["dow"] >= 5)
        p, why = engine.risk_with_reasons(base)
        st.markdown(f"### Predicted risk: <span style='color:{_risk_color(p*100)}'>{p*100:.0f}%</span>", unsafe_allow_html=True)
        if why:
            st.write("Pushing risk up: " + ", ".join(f"**{w['feature']}** (+{w['effect']} pts)" for w in why))
        if p >= 0.5:
            st.warning("High risk: the scheduler would send the reminder earlier and queue a gentle follow-up.")

        st.divider()
        L, Rr = st.columns(2, gap="large")
        with L:
            st.markdown("**Model comparison** (time-based test set)")
            st.dataframe(pd.DataFrame(R["comparison"]).rename(columns={"model": "Model", "cv_auc": "CV AUC", "test_auc": "Test AUC", "test_f1": "F1", "brier": "Brier"}), hide_index=True, use_container_width=True)
            roc = pd.DataFrame(R["roc"])
            diag = pd.DataFrame({"fpr": [0, 1], "tpr": [0, 1]})
            st.altair_chart(
                alt.Chart(roc).mark_line(color=BLUE, strokeWidth=3).encode(x=alt.X("fpr:Q", title="False positive rate"), y=alt.Y("tpr:Q", title="True positive rate"))
                + alt.Chart(diag).mark_line(color="#9ca3af", strokeDash=[5, 5]).encode(x="fpr:Q", y="tpr:Q"), use_container_width=True)
            st.caption(f"ROC curve, AUC = {R['auc']}. Dashed line = random guessing.")
        with Rr:
            imp = pd.DataFrame(R["importance"])
            st.markdown("**What drives missed doses** (permutation importance)")
            st.altair_chart(alt.Chart(imp).mark_bar(color=BLUE, cornerRadiusEnd=5).encode(
                x=alt.X("importance:Q", title="AUC lost when the feature is shuffled"), y=alt.Y("label:N", sort="-x", title=None)), use_container_width=True)
            cm = R["confusion"]
            cmdf = pd.DataFrame([dict(actual=a_, predicted=p_, n=cm[i][j]) for i, a_ in enumerate(["Taken", "Missed"]) for j, p_ in enumerate(["Taken", "Missed"])])
            base_c = alt.Chart(cmdf).encode(x=alt.X("predicted:N", title="Predicted"), y=alt.Y("actual:N", title="Actual"))
            st.altair_chart(base_c.mark_rect().encode(color=alt.Color("n:Q", legend=None, scale=alt.Scale(scheme="blues")))
                            + base_c.mark_text(fontSize=22).encode(text="n:Q"), use_container_width=True)

    # ------------------------------------------------------------ 2. anomalies
    with t2:
        st.subheader("Is the routine drifting?")
        st.write("An **Isolation Forest** learns what a normal day looks like (reply delay, messages, adherence, mood) and scores every new day. No labels needed.")
        inj = st.toggle("Simulate a slow decline starting on day 33", value=True)
        d = engine.anomaly_scan(inj)
        line = alt.Chart(d).mark_line(color=BLUE).encode(x=alt.X("day:Q", title="Day"), y=alt.Y("anomaly_score:Q", title="Anomaly score (higher = more unusual)"))
        pts = alt.Chart(d[d.flag]).mark_point(color=RED, size=110, filled=True).encode(x="day:Q", y="anomaly_score:Q", tooltip=["day", "reply_delay_min", "adherence_pct", "mood"])
        st.altair_chart(line + pts, use_container_width=True)
        flagged = d[d.flag]
        if len(flagged) and inj:
            first = int(flagged.day.min())
            st.error(f"First unusual day detected: day {first}. The family would get a soft early-warning: "
                     f"replies are slower, messages fewer, mood lower than {pname}'s own normal.")
        elif len(flagged):
            st.info(f"{len(flagged)} borderline day(s) flagged. This is a normal false-alarm rate for a sensitive detector.")
        else:
            st.success("Routine looks normal.")
        st.caption("Demo stream is simulated for the presentation. In production the same model reads the real daily numbers from the database. This flags a change, it never diagnoses.")

    # ------------------------------------------------------------ 3. mood
    with t3:
        st.subheader("Mood classifier for Urdu / Roman Urdu / English")
        st.write("A **TF-IDF character n-gram + Logistic Regression** model, trained by us. Character n-grams survive Roman-Urdu spelling variety (*thakan / thakaan / thakawat*). It works offline, unlike the LLM.")
        txt = st.text_input("Type something a parent might say", "bachon ki bohat yaad aa rahi hai aur akela hoon")
        if txt.strip():
            lab, probs, score = engine.predict_mood(txt)
            pdf = pd.DataFrame({"mood": list(probs), "probability": list(probs.values())})
            st.markdown(f"**Predicted mood: {lab}**  ·  score {score:+.2f}")
            st.altair_chart(alt.Chart(pdf).mark_bar(cornerRadiusEnd=5).encode(
                x=alt.X("probability:Q", scale=alt.Scale(domain=[0, 1])), y=alt.Y("mood:N", sort="-x", title=None),
                color=alt.condition(alt.datum.mood == lab, alt.value(BLUE), alt.value("#cbd5e1"))).properties(height=170), use_container_width=True)
            if lab in ("lonely", "unwell"):
                st.caption("A real deployment would hand `unwell` to the safety layer and tell the family about repeated `lonely` messages.")
        trend = engine.mood_trend(db.get_chat(pid, 80))
        st.markdown(f"**Mood trend across {pname}'s latest messages**")
        if len(trend) >= 2:
            st.altair_chart(alt.Chart(trend).mark_line(point=True, color=BLUE).encode(
                x=alt.X("n:Q", title="Message #"), y=alt.Y("score:Q", scale=alt.Scale(domain=[-1, 1]), title="Mood score"),
                tooltip=["text", "mood", "score"]), use_container_width=True)
        else:
            st.info("Talk to the companion from the parent window and the mood curve will build up here.")
        cm = MO["confusion"]; labs = MO["labels"]
        cmdf = pd.DataFrame([dict(actual=a_, predicted=p_, n=cm[i][j]) for i, a_ in enumerate(labs) for j, p_ in enumerate(labs)])
        base_c = alt.Chart(cmdf).encode(x=alt.X("predicted:N"), y=alt.Y("actual:N"))
        with st.expander("Confusion matrix on sentences the model never saw"):
            st.altair_chart(base_c.mark_rect().encode(color=alt.Color("n:Q", legend=None, scale=alt.Scale(scheme="greens")))
                            + base_c.mark_text().encode(text="n:Q"), use_container_width=True)
            st.caption(f"Accuracy {MO['accuracy']:.0%}, macro-F1 {MO['macro_f1']:.2f} on {MO['n_test']} test messages whose seed phrases were held out of training.")

    # ------------------------------------------------------------ 4. method
    with t4:
        st.subheader("Pipeline, and what we are honest about")
        st.markdown(f"""
**Data.** No real patient data. A simulator writes realistic habits (night doses forgotten more, looser weekends, momentum after a miss, lower mood before a miss) into **{R['n_rows']} dose records** ({R['miss_rate']:.0%} missed). The mood set is synthetic too.

**Avoiding data leakage.** Risk model: *time-based* split, trained on the first {R['n_train']} doses and tested on the last {R['n_test']}, validated with `TimeSeriesSplit`. A random split would let the model peek at the future. Mood model: test sentences come from seed phrases **removed from training**, so the score reflects generalisation, not memorisation.

**Model selection.** Logistic Regression, Random Forest and Gradient Boosting compared on CV AUC and held-out test AUC, F1 and Brier score. The winner is **{R['best_model']}**. Because the simulator's ground truth is roughly logistic, the simpler model winning is expected, and it is also the most explainable.

**Explainability.** Global: permutation importance. Local: per-dose occlusion drivers shown next to every prediction.

**Limits.** Scores come from simulated data, so they show the pipeline works, not clinical accuracy. With real families, the same code would be retrained on `med_log` and check-in history. These models flag patterns for the family to check. They never diagnose and never change medication.
""")
        if st.button("Retrain all models now"):
            with st.spinner("Training..."):
                engine._cache.clear(); from . import train as _t; _t.run()
            st.success("Retrained. Reload the page to see updated numbers.")
