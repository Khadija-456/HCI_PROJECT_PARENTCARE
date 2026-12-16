"""The 'ML Insights' page (called from app.py). Plain-language view for families: no model scores or
confusion matrices here. The technical version lives in ml/page_technical.py."""
import html as _html

import altair as alt
import pandas as pd
import streamlit as st

from . import engine

GREEN, AMBER, RED, BLUE, GREY = "#10b981", "#f59e0b", "#ef4444", "#3b82f6", "#cbd5e1"

MOOD_TEXT = {"happy": "Cheerful", "neutral": "Calm", "tired": "Tired", "lonely": "Missing company", "unwell": "Not feeling well"}
MOOD_PILL = {"happy": "pill-green", "neutral": "pill-blue", "tired": "pill-orange", "lonely": "pill-orange", "unwell": "pill-red"}

# the model's drivers, said the way a person would say them
REASON_TEXT = {
    "Time of day": "this time of day is easier to forget",
    "Which medicine slot": "this time of day is easier to forget",
    "Day of week": "weekends are less regular",
    "Weekend": "weekends are less regular",
    "Took previous dose": "an earlier dose today was not taken",
    "Adherence, last 3 days": "fewer doses were taken over the last few days",
    "Avg reply delay, last 3 days (min)": "replies have been slower lately",
    "Yesterday's mood score": "mood has been lower lately",
    "Reminders sent for this dose": "no reminder has gone out yet",
}


def _e(x):
    return _html.escape(str(x))


def _risk_level(r):
    if r >= 60:
        return "Likely to need a reminder", "pill-red", RED
    if r >= 35:
        return "Might need a nudge", "pill-orange", AMBER
    return "Likely on track", "pill-green", GREEN


def _because(reasons):
    seen, out = set(), []
    for w in reasons:
        t = REASON_TEXT.get(w["feature"])
        if t and t not in seen:
            seen.add(t); out.append(t)
    return out


def _tile(icon, tone, label, value, note):
    return (f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-row"><div style="min-width:0">'
            f'<div class="kpi-value">{value}</div><div class="kpi-note">{note}</div></div>'
            f'<div class="kpi-ico {tone}">{icon}</div></div></div>')


def _section(md, title, sub):
    md(f'<div class="section-title" style="margin-top:22px">{title}</div><div class="chart-caption" style="margin:-6px 0 12px">{sub}</div>')


def render(db, pid, pname, header, md):
    header("SMART INSIGHTS", "ML Insights",
           f"A gentle look at how {pname}'s routine is going, so the family can step in early. These are patterns, not diagnoses.")
    with st.spinner("Getting insights ready..."):
        engine.ensure_trained()

    meds = db.get_medicines(pid)
    weekly = db.get_weekly_adherence(pid, meds=meds)

    # ---- mood from the parent's own messages
    chat = db.get_chat(pid, 80)
    try:
        trend = engine.mood_trend(chat, last=30)
    except Exception:
        trend = pd.DataFrame()
    mood_now = float(trend["score"].tail(8).mean()) if len(trend) else None

    # ---- medicine risk (only doses not yet taken)
    rows = engine.risk_table(meds, weekly, mood_now if mood_now is not None else 0.3) if meds else []
    pending = [r for r in rows if r["status"] != "Taken"]
    watch = [r for r in pending if r["risk"] >= 35]

    # ---- adherence summary
    done = [w for w in weekly[:-1] if w["pct"] is not None]
    wk_avg = round(sum(w["pct"] for w in done) / len(done)) if done else None
    direction, d_note = "Steady", "about the same as before"
    if len(done) >= 4:
        recent = sum(w["pct"] for w in done[-3:]) / 3
        earlier = sum(w["pct"] for w in done[:-3]) / len(done[:-3])
        if recent - earlier >= 8:
            direction, d_note = "Improving", "better than earlier this week"
        elif earlier - recent >= 8:
            direction, d_note = "Slipping", "lower than earlier this week"

    if mood_now is None:
        mood_val, mood_note = "No chats yet", "mood appears after a few messages"
    elif mood_now >= 0.25:
        mood_val, mood_note = "Positive", "from recent messages"
    elif mood_now >= -0.15:
        mood_val, mood_note = "Calm", "from recent messages"
    else:
        mood_val, mood_note = "Feeling low", "worth a friendly call"

    c = st.columns(3, gap="medium")
    with c[0]:
        if not meds:
            md(_tile("💊", "b", "Today's medicines", "None added", "add a medicine to see insights"))
        elif not pending:
            md(_tile("✅", "g", "Today's medicines", "All done", "every dose taken today"))
        elif watch:
            md(_tile("🔔", "a", "Needs a nudge today", f"{len(watch)} of {len(pending)} doses", "might be missed"))
        else:
            md(_tile("💊", "g", "Today's medicines", "On track", f"{len(pending)} dose(s) still to come"))
    with c[1]:
        md(_tile("📈", "g" if direction != "Slipping" else "a", "Medicine routine, last 7 days",
                 f"{wk_avg}% taken" if wk_avg is not None else "Not enough data", d_note if wk_avg is not None else "builds up daily"))
    with c[2]:
        md(_tile("💬", "b" if mood_now is None or mood_now >= -0.15 else "a", f"{pname}'s mood", mood_val, mood_note))

    # ------------------------------------------------------------ today's doses
    _section(md, "Today's doses", "Which doses may need a reminder, and why. Doses already taken are marked done.")
    if not meds:
        st.info("Add a medicine first and its insights will appear here.")
    else:
        order = sorted(rows, key=lambda r: (r["status"] == "Taken", -r["risk"]))
        html_rows = []
        for r in order:
            if r["status"] == "Taken":
                badge, why, bar = '<span class="pill pill-green">Taken</span>', "Already taken today. Nothing to do.", ""
            else:
                label, pcls, col = _risk_level(r["risk"])
                badge = f'<span class="pill {pcls}">{label}</span>'
                b = _because(r["reasons"])
                why = ("Because " + " and ".join(b[:2]) + ".") if b else "Nothing unusual stands out."
                bar = (f'<div style="height:7px;border-radius:6px;background:#E6F0EC;margin-top:8px;overflow:hidden">'
                       f'<div style="width:{max(r["risk"], 4)}%;height:100%;background:{col};border-radius:6px"></div></div>')
            html_rows.append(
                f'<div class="row"><div class="row-main"><div class="row-title">{_e(r["medicine"])} · {_e(r["time"])}</div>'
                f'<div class="row-sub">{why}</div>{bar}</div><div style="text-align:right">{badge}</div></div>')
        md('<div class="card">' + "".join(html_rows) + "</div>")
        if any(r["risk"] >= 60 for r in pending):
            st.caption("For the high-risk doses, the reminder system sends the message a little earlier and follows up gently.")

    # ------------------------------------------------------------ weekly routine
    _section(md, "This week's routine", "Share of today's medicine list that was taken each day.")
    wdf = pd.DataFrame([dict(Day=w["label"], Taken=w["pct"]) for w in weekly if w["pct"] is not None])
    if len(wdf) >= 1:
        order_days = [w["label"] for w in weekly]
        chart = alt.Chart(wdf).mark_bar(cornerRadiusTopLeft=8, cornerRadiusTopRight=8, size=34).encode(
            x=alt.X("Day:N", sort=order_days, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Taken:Q", scale=alt.Scale(domain=[0, 100]), title="Doses taken (%)"),
            color=alt.Color("Taken:Q", legend=None, scale=alt.Scale(domain=[0, 60, 100], range=[AMBER, AMBER, GREEN])),
            tooltip=["Day", alt.Tooltip("Taken:Q", title="Taken %")]).properties(height=240)
        st.altair_chart(chart, use_container_width=True)
        if direction == "Slipping":
            st.warning(f"The last few days are lower than earlier this week. A quick call to {pname} might help.")
        elif direction == "Improving":
            st.success("The routine is getting better. Nice.")
    else:
        st.info("The chart fills in as the days go by.")

    # ------------------------------------------------------------ mood
    _section(md, f"How {pname} has been feeling", "Read from the messages sent to the companion. Works in Urdu, Roman Urdu and English.")
    if len(trend) >= 2:
        t = trend.copy()
        t["Feeling"] = t["mood"].map(MOOD_TEXT)
        t.loc[t["conf"] < 0.45, "Feeling"] = "Unclear"
        line = alt.Chart(t).mark_line(point=alt.OverlayMarkDef(size=70, filled=True), color=BLUE, strokeWidth=3).encode(
            x=alt.X("n:Q", title="Recent messages (oldest to newest)", axis=alt.Axis(tickMinStep=1)),
            y=alt.Y("score:Q", scale=alt.Scale(domain=[-1, 1]), title=None,
                    axis=alt.Axis(values=[-1, 0, 1], labelExpr="datum.value==1?'Happy':datum.value==0?'Okay':'Low'")),
            tooltip=[alt.Tooltip("text:N", title="Message"), alt.Tooltip("Feeling:N")]).properties(height=220)
        st.altair_chart(line, use_container_width=True)
        recent_rows = []
        for _, r in t.tail(4).iloc[::-1].iterrows():
            txt = r["text"] if len(r["text"]) <= 90 else r["text"][:87] + "..."
            unsure = r["conf"] < 0.45
            tag = '<span class="pill pill-grey">Unclear</span>' if unsure else f'<span class="pill {MOOD_PILL.get(r["mood"], "pill-grey")}">{MOOD_TEXT.get(r["mood"], r["mood"])}</span>'
            recent_rows.append(
                f'<div class="row"><div class="row-main"><div class="row-sub" style="margin:0">“{_e(txt)}”</div></div>'
                f'{tag}</div>')
        md('<div class="card"><div class="card-title" style="font-size:16px">Latest messages</div>' + "".join(recent_rows) + "</div>")
        if mood_now is not None and mood_now < -0.15:
            st.warning(f"{pname} has sounded a bit low in recent messages. A call or visit could mean a lot.")
    else:
        st.info(f"Once {pname} chats with the companion a few times, the mood picture appears here.")

    # ------------------------------------------------------------ gentle footer
    st.write("")
    with st.expander("How do these insights work?"):
        st.markdown(
            "- **Dose reminders:** we look at the time of day, recent habits and mood to guess which doses might be forgotten.\n"
            "- **Mood:** the companion reads the tone of recent messages, even with Roman Urdu spelling.\n"
            "- **Always a helper, never a doctor:** these insights point out patterns for the family to check. "
            "They never diagnose anything and never change a medicine.")
