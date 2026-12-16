"""
Parent Care Companion - the ONE integrated app (Member 1's screens on top of Members 2, 3 and 4).

    streamlit run app.py

Family phone  : register / log in  -> dashboard, medicines, history, alerts, profile
Parent phone  : enter the 6-digit link code -> big simple screen, chat, voice
Behind the scenes (all real, no sample data):
    db.py          Member 2  - SQLite shared by both phones
    ai_agent.py    Member 3  - Urdu / Roman Urdu understanding (Groq LLM, keyword backup if offline)
    member4/       Member 4  - scheduler: reminders, check-ins, follow-ups, family alerts, voice, Telegram/WhatsApp
"""
import os, time
os.environ["TZ"] = "Asia/Karachi"   # server runs on UTC; make reminders follow Pakistan time
try:
    time.tzset()
except AttributeError:
    pass
import base64
import hashlib
import html as _html
import os
import re
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import db
from icons import ico, icon_css, page_icon
from theme import build_css, hero_css, narrow_css, urdu_flow_css

st.set_page_config(page_title="Parent Care Companion", page_icon=page_icon(), layout="wide", initial_sidebar_state="expanded")

@st.cache_resource
def _seed_if_empty():
    """Free cloud hosting wipes the database file when the app sleeps. If it is empty, refill demo data."""
    with db._db() as c:
        empty = c.execute("SELECT COUNT(*) FROM families").fetchone()[0] == 0
    if empty:                      # seed AFTER the read finished (seeding inside it would lock up PostgreSQL)
        db.seed_demo_data()
    return True


_seed_if_empty()


APP_DIR = Path(__file__).parent
WELCOME_IMAGE = APP_DIR / "assets" / "family_care_welcome.jpg"

# ------------------------------------------------------------------ Member 4 + Member 3 ------
from member4 import automation, inbound, messaging, state as m4state, voice  # noqa: E402
from member4 import templates as MT  # noqa: E402
from member4.config import cfg  # noqa: E402
from member4.scheduler import ensure_running  # noqa: E402


@st.cache_resource
def start_background_automation():
    """Start reminders / check-ins / follow-ups ONCE per server (not once per click)."""
    ensure_running()
    return True


start_background_automation()


def ai_mode():
    """What is answering the parent right now?  (shown to the family so nothing is a black box)"""
    if os.getenv("GROQ_API_KEY"):
        return "Groq AI (Urdu understanding)"
    return "Keyword backup (no GROQ_API_KEY)"


# ------------------------------------------------------------------ theme ----------------------
@st.cache_resource
def _hero_b64():
    try:
        return base64.b64encode(WELCOME_IMAGE.read_bytes()).decode()
    except OSError:
        return None


st.markdown(build_css(), unsafe_allow_html=True)
st.markdown(icon_css(), unsafe_allow_html=True)

# ------------------------------------------------------------------ language -------------------
UI = {
    "English": {
        "choose_language": "Choose your language", "language_hint": "You can change this later from the language menu.",
        "child": "I am the Child / Family Member", "parent": "I am the Parent",
        "child_desc": "Create the family account or log in, add medicines and see how your parent's day is going.",
        "parent_desc": "Connect to your child's account using the 6-digit code they shared with you.",
        "code_ready": "Your parent-linking code",
        "expires": "This code works once and expires 24 hours after it was created.",
        "copy_note": "Share this code with your parent. They must enter it on their own phone.",
        "continue_child": "Continue to the family dashboard", "parent_connect": "Connect parent account",
        "enter_code": "Enter the 6-digit code", "connect": "Verify code & connect",
        "linked": "Parent account connected successfully.",
        "language": "Language", "dashboard": "Dashboard", "medicines": "Medicines", "history": "Check-in History",
        "notifications": "Notifications", "chat": "Parent Chat", "profile": "Parent Profile", "demo": "Demo Tools", "ml": "ML Insights",
        "switch_role": "Return to start", "logout": "Sign out",
        "tab_plogin": "Log in", "tab_pfirst": "First time (code)",
        "phone": "Your phone number", "pin": "PIN (4–6 digits)", "pin2": "Type the PIN again", "login_btn": "Log in",
        "pin_hint": "Already connected once? Log in with your phone number and PIN. No code needed.",
        "set_pin_title": "Choose your login", "save_continue": "Save & continue",
        "set_pin_sub": "Choose a PIN. Next time you only need your phone number and this PIN, not a new code.",
    },
    "اردو": {
        "choose_language": "اپنی زبان منتخب کریں", "language_hint": "آپ بعد میں بھی زبان تبدیل کر سکتے ہیں۔",
        "child": "میں بچہ / خاندان کا فرد ہوں", "parent": "میں والدین ہوں",
        "child_desc": "خاندانی اکاؤنٹ بنائیں یا لاگ اِن کریں، ادویات شامل کریں اور والدین کا دن دیکھیں۔",
        "parent_desc": "اپنے بچے کا دیا ہوا 6 ہندسوں کا کوڈ درج کرکے اکاؤنٹ منسلک کریں۔",
        "code_ready": "والدین کو منسلک کرنے کا کوڈ",
        "expires": "یہ کوڈ صرف ایک بار کام کرتا ہے اور 24 گھنٹے بعد ختم ہو جاتا ہے۔",
        "copy_note": "یہ کوڈ اپنے والدین کے ساتھ شیئر کریں۔ انہیں اپنے فون پر درج کرنا ہوگا۔",
        "continue_child": "فیملی ڈیش بورڈ پر جائیں", "parent_connect": "والدین کا اکاؤنٹ منسلک کریں",
        "enter_code": "6 ہندسوں کا کوڈ درج کریں", "connect": "کوڈ کی تصدیق کرکے منسلک کریں",
        "linked": "والدین کا اکاؤنٹ کامیابی سے منسلک ہوگیا۔",
        "language": "زبان", "dashboard": "ڈیش بورڈ", "medicines": "ادویات", "history": "چیک اِن کی ہسٹری",
        "notifications": "اطلاعات", "chat": "والدین سے گفتگو", "profile": "والدین کی پروفائل", "demo": "ڈیمو ٹولز", "ml": "ایم ایل بصیرت",
        "switch_role": "ابتدائی صفحے پر واپس جائیں", "logout": "سائن آؤٹ",
        "tab_plogin": "لاگ اِن", "tab_pfirst": "پہلی بار (کوڈ)",
        "phone": "آپ کا فون نمبر", "pin": "پن (4 سے 6 ہندسے)", "pin2": "پن دوبارہ لکھیں", "login_btn": "لاگ اِن کریں",
        "pin_hint": "پہلے ایک بار منسلک ہو چکے ہیں؟ اپنے فون نمبر اور پن سے لاگ اِن کریں۔ کوڈ کی ضرورت نہیں۔",
        "set_pin_title": "اپنا لاگ اِن منتخب کریں", "save_continue": "محفوظ کریں اور آگے بڑھیں",
        "set_pin_sub": "ایک پن منتخب کریں۔ اگلی بار صرف فون نمبر اور یہی پن چاہیے ہوگا، نیا کوڈ نہیں۔",
    },
}

PARENT_UI = {
    "English": {"hello": "Aap kaisi hain aaj?", "sub": "I'm here if you want to talk or need anything.",
                "routine": "YOUR DAILY ROUTINE", "progress": "A little progress, every day",
                "taken_btn": "I took", "unwell": "I am not feeling well", "help": "I need help", "good": "I am feeling good",
                "good_text": "Main bilkul theek hoon.", "unwell_text": "Meri tabiyat theek nahi hai.", "help_text": "Mujhe madad chahiye.",
                "talk": "Talk to your companion", "talk_sub": "Aap bol kar ya likh kar baat kar sakte hain. / You can speak or type.",
                "voice": "Voice message / Awaaz se baat karein", "text": "Text message / Paighaam likhein",
                "send": "Send message / Paighaam bhejein", "placeholder": "Yahan apna message likhein…"},
    "اردو": {"hello": "آپ آج کیسی/کیسے ہیں؟", "sub": "میں یہاں ہوں، بات کرنی ہو یا کچھ چاہیے ہو تو بتائیں۔",
             "routine": "آپ کا روزانہ معمول", "progress": "روز تھوڑی سی پیش رفت",
             "taken_btn": "میں نے لے لی:", "unwell": "میری طبیعت ٹھیک نہیں", "help": "مجھے مدد چاہیے", "good": "میں بالکل ٹھیک ہوں",
             "good_text": "میں بالکل ٹھیک ہوں۔", "unwell_text": "میری طبیعت ٹھیک نہیں ہے۔", "help_text": "مجھے مدد چاہیے۔",
             "talk": "اپنے ساتھی سے بات کریں", "talk_sub": "آپ بول کر یا لکھ کر بات کر سکتے ہیں۔",
             "voice": "آواز سے بات کریں", "text": "پیغام لکھیں",
             "send": "پیغام بھیجیں", "placeholder": "اپنا پیغام یہاں لکھیں…"},
}


def tr(key):
    lang = st.session_state.get("app_language") or "English"
    return UI.get(lang, UI["English"]).get(key, UI["English"].get(key, key))


def pu(key):
    lang = st.session_state.get("app_language") or "English"
    return PARENT_UI.get(lang, PARENT_UI["English"])[key]


# ------------------------------------------------------------------ session + login memory -----
for _k, _v in {"app_language": None, "role": None, "pid": None, "token": None, "page": "Dashboard",
               "client_id": secrets.token_hex(8), "flash": None}.items():
    st.session_state.setdefault(_k, _v)


def restore_session():
    """A page refresh must not log anybody out (and the one-time parent code can't be reused)."""
    if st.session_state.role is not None:
        return
    token = st.query_params.get("s")
    sess = db.get_session(token) if token else None
    if sess:
        st.session_state.token = token
        st.session_state.pid = sess["parent_id"]
        st.session_state.role = "child" if sess["role"] == "family" else "parent"
        if st.session_state.app_language is None:
            st.session_state.app_language = "اردو" if st.query_params.get("l") == "ur" else "English"


def login_as(pid, kind):
    """kind = 'family' or 'parent'."""
    token = db.create_session(pid, kind)
    st.session_state.token, st.session_state.pid = token, pid
    st.session_state.role = "child" if kind == "family" else "parent"
    st.session_state.page = "Dashboard"
    st.query_params["s"] = token
    st.query_params["l"] = "ur" if st.session_state.app_language == "اردو" else "en"


def logout():
    if st.session_state.token:
        db.delete_session(st.session_state.token)
    st.query_params.clear()
    for k in ("token", "pid", "role", "_sig", "voice_hash"):
        st.session_state[k] = None
    st.session_state.pop("voice_edit", None)
    st.session_state.page = "Dashboard"
    st.rerun()


def set_language(lang):
    st.session_state.app_language = lang
    if st.query_params.get("s"):
        st.query_params["l"] = "ur" if lang == "اردو" else "en"


restore_session()


# ------------------------------------------------------------------ small helpers ---------------
def esc(x):
    return _html.escape(str(x))


def md(s):
    """Render an HTML snippet. Newlines are collapsed so Markdown never mistakes indented HTML for code."""
    st.markdown(re.sub(r"\n\s*", "", s.strip()), unsafe_allow_html=True)


def header(kicker, title, subtitle):
    md(f'<div class="eyebrow">{kicker}</div><div class="page-title">{title}</div><div class="sub-title">{subtitle}</div>')
    st.write("")


PILL_CLASS = {"Taken": "pill-green", "Answered": "pill-green", "Completed": "pill-green", "Pending": "pill-orange",
              "Unanswered": "pill-red", "Skipped": "pill-grey", "Not confirmed": "pill-orange", "Needs attention": "pill-red",
              "Urgent": "pill-red", "Follow-up": "pill-orange", "Update": "pill-blue"}


def pill(status):
    return f'<span class="pill {PILL_CLASS.get(status, "pill-grey")}">{esc(status)}</span>'


def kpi(icon, tone, label, value, note):
    return (f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-row"><div style="min-width:0">'
            f'<div class="kpi-value">{value}</div><div class="kpi-note">{note}</div></div><div class="kpi-ico {tone}">{icon}</div></div></div>')


def nav_button(label, icon, key=None):
    active = st.session_state.page == key
    if st.sidebar.button(label, icon=icon, use_container_width=True, type="primary" if active else "secondary", key="nav_" + key):
        st.session_state.page = key
        st.rerun()


def day_greeting():
    h = datetime.now().hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


def sort_key(t):
    c = m4state.parse_clock(t)
    return datetime.combine(date.today(), c) if c else datetime.max


def time_options():
    out, t = [], datetime(2000, 1, 1, 6, 0)
    while t <= datetime(2000, 1, 1, 22, 30):
        out.append(t.strftime("%I:%M %p").lstrip("0"))
        t += timedelta(minutes=30)
    return out


def is_due(time_text):
    c = m4state.parse_clock(time_text)
    return bool(c) and datetime.combine(date.today(), c) <= datetime.now()


def flash_show():
    f = st.session_state.get("flash")
    if f:
        kind, text = f
        {"success": st.success, "warning": st.warning, "error": st.error}.get(kind, st.info)(text)
        st.session_state.flash = None


NOTE_TITLES = {
    "missed_checkin": "Check-in unanswered", "medicine_unconfirmed": "Medicine not confirmed",
    "many_missed_checkins": "Several check-ins missed today", "checkin_recovered": "Parent replied (good news)",
    "feeling_unwell": "Parent reported feeling unwell", "help_requested": "Parent asked for help", "alert": "Needs attention",
}


def live_signature(pid):
    return db.get_live_fingerprint(pid)


@st.fragment(run_every=5)
def live_watch(pid):
    """Every 5 s: did anything change in the shared database (a reminder was sent, the parent answered, an alert)?
    If yes, redraw the page. This is what makes the two phones feel connected."""
    sig = live_signature(pid)
    old = st.session_state.get("_sig")
    st.session_state["_sig"] = sig
    if old is not None and old != sig:
        st.rerun()


# ------------------------------------------------------------------ charts --------------------
INK, MUTED = "#10281D", "#58706A"
EMERALD, AMBER, SKY, CORAL, GREY = "#10B981", "#F59E0B", "#0EA5E9", "#F43F5E", "#E2E8F0"


def donut(parts, centre_big, centre_small, height=215):
    parts = [p for p in parts if p[1] > 0] or [("No data yet", 1, GREY)]
    df = pd.DataFrame({"label": [p[0] for p in parts], "value": [p[1] for p in parts], "color": [p[2] for p in parts]})
    arc = alt.Chart(df).mark_arc(innerRadius=66, outerRadius=98, cornerRadius=9, padAngle=0.045).encode(
        theta=alt.Theta("value:Q", stack=True), color=alt.Color("color:N", scale=None, legend=None),
        tooltip=[alt.Tooltip("label:N", title="Status"), alt.Tooltip("value:Q", title="Count")])
    big = alt.Chart(pd.DataFrame({"t": [centre_big]})).mark_text(size=34, fontWeight=700, color=INK, dy=-8, font="DM Sans, sans-serif").encode(text="t:N")
    small = alt.Chart(pd.DataFrame({"t": [centre_small]})).mark_text(size=13, color=MUTED, dy=18, font="DM Sans, sans-serif").encode(text="t:N")
    st.altair_chart(alt.layer(arc, big, small).properties(height=height, background="transparent").configure_view(stroke=None),
                    use_container_width=True, theme=None)


def legend(items):
    md('<div class="legend">' + "".join(
        f'<span><i style="background:{c}"></i>{esc(l)}{" · " + str(v) if v != "" else ""}</span>' for l, v, c in items) + '</div>')


def week_chart(rows):
    df = pd.DataFrame({
        "day": [r["label"] for r in rows],
        "pct": [r["pct"] if r["pct"] is not None else 0 for r in rows],
        "label": [f'{r["pct"]}%' if r["pct"] is not None else "no data" for r in rows],
        "today": [r["label"] == "Today" for r in rows],
        "color": [GREY if r["pct"] is None else EMERALD if r["pct"] >= 100 else AMBER if r["pct"] >= 60 else CORAL for r in rows]})
    base = alt.Chart(df).encode(
        x=alt.X("day:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, domain=False, ticks=False, labelColor=MUTED, labelFontSize=13, labelPadding=8)),
        y=alt.Y("pct:Q", title=None, scale=alt.Scale(domain=[0, 118]),
                axis=alt.Axis(values=[0, 50, 100], grid=True, gridColor="#DDEFE7", gridDash=[3, 4], domain=False, ticks=False, labelColor=MUTED, labelFontSize=12)))
    bars = base.mark_bar(cornerRadiusTopLeft=11, cornerRadiusTopRight=11, size=36).encode(
        color=alt.Color("color:N", scale=None, legend=None),
        opacity=alt.condition("datum.today", alt.value(1), alt.value(0.8)),
        tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("label:N", title="Medicines confirmed")])
    labels = base.mark_text(dy=-9, fontSize=12.5, fontWeight=700, color=INK).encode(text="label:N")
    st.altair_chart(alt.layer(bars, labels).properties(height=215, background="transparent").configure_view(stroke=None),
                    use_container_width=True, theme=None)


def bubbles_html(pid, parent_label, limit=None, big=False):
    rows = db.get_chat(pid, limit=limit or 100)
    extra = ' style="font-size:17px;padding:14px 18px"' if big else ""
    return "".join(
        f'<div class="chat-who" style="text-align:{"right" if r["role"] == "assistant" else "left"}">'
        f'{"Companion" if r["role"] == "assistant" else esc(parent_label)}</div>'
        f'<div class="chat-bubble {"chat-bot" if r["role"] == "assistant" else "chat-parent"}"{extra}>{esc(r["content"])}</div>'
        for r in rows)


def talk_to_companion(pid, text, audio_reply=False):
    """The ONE path a parent message takes:  text -> Member 3's AI -> Member 2's database -> Member 4's alerts."""
    out = inbound.handle_for_parent(pid, text=text)
    if audio_reply and out.get("reply"):
        st.session_state["last_reply_audio"] = voice.speak(out["reply"])
    return out


def send_voice_message(pid):
    """Runs as a button callback, i.e. BEFORE the text box is drawn again, so it may clear the box safely."""
    talk_to_companion(pid, st.session_state.get("voice_edit", ""), audio_reply=st.session_state.get("voice_replies", False))
    st.session_state.voice_hash = None
    st.session_state.voice_edit = ""


def confirm_medicine(pid, med, parent_name):
    """Parent presses 'I took <medicine>' - an explicit confirmation by the parent herself."""
    db.update_medicine_status(med["id"], "Taken")
    db.save_chat("user", f"Maine {med['name']} le li hai.", pid)
    db.save_chat("assistant", f"Shabash {parent_name}! {med['name']} ki confirmation note kar li hai.", pid)


# ======================================================================================
#  START SCREENS: language -> who are you -> family login/register  |  parent link code
# ======================================================================================
urdu_mode = st.session_state.app_language == "اردو"

if st.session_state.app_language is None:
    md(hero_css(_hero_b64()))
    md("""
    <section class="welcome-hero"><div class="welcome-copy">
      <span class="chip">PARENT CARE COMPANION</span>
      <h1>Care feels closer<br>when we stay connected.</h1>
      <p>A thoughtful space for everyday family care, check-ins and peace of mind — bringing parents and children a little closer, every day.</p>
      <div class="pick">Choose your language / اپنی زبان منتخب کریں</div>
    </div></section>
    """)
    with st.container(key="welcome_actions"):
        a, b = st.columns(2, gap="medium")
        with a:
            if st.button("Continue in English", type="primary", use_container_width=True):
                set_language("English"); st.rerun()
        with b:
            if st.button("اردو میں جاری رکھیں", use_container_width=True):
                set_language("اردو"); st.rerun()
    md('<div class="welcome-foot">Your language choice will be used throughout the app.</div>')
    st.stop()

ROLE_TITLE = {"English": "Who is using the app today?", "اردو": "آج ایپ کون استعمال کر رہا ہے؟"}

if st.session_state.role is None:
    md(narrow_css(1000))
    if urdu_mode:
        md(urdu_flow_css())
    md(f"""<div style="text-align:center;padding:8px 0 4px">
      <div class="brand-mark" style="margin:0 auto 12px;width:64px;height:64px;border-radius:20px">{ico('logo', 56)}</div>
      <div class="eyebrow">PARENT CARE COMPANION</div>
      <div class="page-title" style="text-align:center">{ROLE_TITLE[st.session_state.app_language]}</div>
      <div class="sub-title" style="text-align:center">{tr('language_hint')}</div></div>""")
    _, mid, _ = st.columns([1, 1, 1])
    with mid:
        chosen = st.selectbox(tr("language"), ["English", "اردو"], index=0 if st.session_state.app_language == "English" else 1, key="global_language_picker")
        if chosen != st.session_state.app_language:
            set_language(chosen); st.rerun()
    st.write("")
    ccol, pcol = st.columns(2, gap="large")
    with ccol:
        with st.container(key="card_role_child"):
            md(f'<div class="role-img">{ico("role_child", 150)}</div><div class="role-title">{tr("child")}</div><div class="role-desc">{tr("child_desc")}</div>')
            if st.button(tr("child"), type="primary", use_container_width=True):
                st.session_state.role = "family_auth"; st.rerun()
    with pcol:
        with st.container(key="card_role_parent"):
            md(f'<div class="role-img">{ico("role_parent", 150)}</div><div class="role-title">{tr("parent")}</div><div class="role-desc">{tr("parent_desc")}</div>')
            if st.button(tr("parent"), type="primary", use_container_width=True):
                st.session_state.role = "parent_link"; st.rerun()
    st.stop()

# ---------------------------------------------------------------- family: log in / register ----
if st.session_state.role == "family_auth":
    md(narrow_css(760))
    if urdu_mode:
        md(urdu_flow_css())
    with st.container(key="card_child_setup"):
        md(f'<div class="eyebrow">CHILD / FAMILY MEMBER</div><div class="page-title">Welcome to Parent Care</div><div class="sub-title">{tr("child_desc")}</div>')
        st.write("")
        tab_login, tab_new = st.tabs(["Log in", "Create account"])
        with tab_login:
            with st.form("login_form"):
                lp = st.text_input("Your phone number", placeholder="03001234567")
                lpw = st.text_input("Password", type="password")
                if st.form_submit_button("Log in", type="primary", use_container_width=True):
                    pid = db.check_login(lp, lpw)
                    if pid is None:
                        st.error("Phone number or password is not correct.")
                    else:
                        login_as(pid, "family"); st.rerun()
            if db.family_exists("03001234567"):
                with st.expander("Demo account (for judges)"):
                    st.code("Phone: 03001234567\nPassword: demo123")
        with tab_new:
            with st.form("register_form"):
                st.markdown("**About you**")
                c1, c2 = st.columns(2)
                child_name = c1.text_input("Your name", placeholder="e.g. Ayesha")
                child_phone = c2.text_input("Your phone number", placeholder="03001234567")
                pw = st.text_input("Choose a password (at least 6 characters)", type="password")
                st.markdown("**About your parent**")
                c3, c4 = st.columns(2)
                parent_name = c3.text_input("Parent's name", placeholder="e.g. Ammi")
                parent_phone = c4.text_input("Parent's phone number", placeholder="03007654321")
                method = st.selectbox("How should the companion talk to your parent?", ["In-app chat", "WhatsApp", "Telegram"])
                times = st.multiselect("Daily check-in times", time_options(), default=["9:00 AM", "2:00 PM", "8:00 PM"])
                consent = st.checkbox("My parent knows about this app and agrees that I can see their check-ins and medicine confirmations.")
                if st.form_submit_button("Create account & generate code", type="primary", use_container_width=True):
                    digits = lambda s: re.sub(r"\D", "", s)  # noqa: E731
                    if not child_name.strip() or not parent_name.strip():
                        st.error("Please enter both names.")
                    elif len(digits(child_phone)) < 10:
                        st.error("Please enter your phone number (at least 10 digits).")
                    elif parent_phone.strip() and digits(parent_phone)[-10:] == digits(child_phone)[-10:]:
                        st.error("Your parent's phone number must be different from yours.")
                    elif len(pw) < 6:
                        st.error("Password must be at least 6 characters.")
                    elif not consent:
                        st.error("Please confirm that your parent agrees. Their consent and privacy matter.")
                    else:
                        try:
                            code = db.save_registration(
                                {"name": child_name.strip(), "phone": child_phone.strip(), "password": pw},
                                {"name": parent_name.strip(), "phone": parent_phone.strip(), "method": method, "checkin_times": times})
                            login_as(db.check_login(child_phone, pw), "family")
                            st.session_state.role = "child_code"
                            st.rerun()
                        except db.FamilyExistsError:
                            st.error("An account with this phone number already exists. Please use the Log in tab.")
    if st.button(tr("switch_role")):
        st.session_state.role = None; st.rerun()
    st.stop()

# ---------------------------------------------------------------- family: show the link code ----
if st.session_state.role == "child_code":
    md(narrow_css(720))
    if urdu_mode:
        md(urdu_flow_css())
    pid = st.session_state.pid
    info = db.get_link_code_info(pid)
    parent = db.get_parent(pid)
    with st.container(key="card_child_code"):
        if info and info["valid"]:
            digits_html = "".join(f'<span class="digit">{esc(d)}</span>' for d in info["code"])
            note = tr("expires")
        else:
            digits_html = f'<span class="pill pill-green">{tr("linked")}</span>' if parent["linked"] else ""
            note = "" if parent["linked"] else "This code has been used or has expired. Generate a new one from Parent Profile."
        md(f"""<div style="text-align:center"><div class="role-img sm">{ico("lock", 96)}</div>
          <div class="page-title" style="text-align:center">{tr('code_ready')}</div>
          <div class="sub-title" style="text-align:center">Account created for {esc(parent['name'])}. Keep this code safe and share it only with them.</div>
          <div class="digit-row">{digits_html}</div>
          <div class="notice">{note}</div>
          <p class="small-muted" style="margin-top:12px">{tr('copy_note')}</p></div>""")
        if st.button(tr("continue_child"), type="primary", use_container_width=True):
            st.session_state.role = "child"; st.rerun()
    st.stop()

# ---------------------------------------------------------------- parent: log in / enter the code ----
if st.session_state.role == "parent_link":
    md(narrow_css(720))
    if urdu_mode:
        md(urdu_flow_css())
    REASONS = {"wrong_code": "This code is not correct. Please check the 6 digits.",
               "used": "This code has already been used. If you connected before, use the Log in tab (phone + PIN).",
               "expired": "This code has expired. Ask your child to generate a new one.",
               "too_many_attempts": "Too many wrong tries. Please wait 10 minutes and try again."}
    with st.container(key="card_parent_link"):
        md(f"""<div class="role-img sm">{ico("link", 96)}</div><div class="page-title" style="text-align:center">{tr('parent_connect')}</div>
          <div class="sub-title" style="text-align:center">{tr('pin_hint')}</div>""")
        st.write("")
        tab_plogin, tab_pfirst = st.tabs([tr("tab_plogin"), tr("tab_pfirst")])
        with tab_plogin:
            with st.form("parent_login_form"):
                pl_phone = st.text_input(tr("phone"), placeholder="03007654321")
                pl_pin = st.text_input(tr("pin"), type="password", max_chars=db.PIN_MAX_LEN)
                if st.form_submit_button(tr("login_btn"), type="primary", use_container_width=True):
                    found, why = db.parent_login(pl_phone, pl_pin, client_id=st.session_state.client_id)
                    if found is not None:
                        login_as(found, "parent"); st.rerun()
                    elif why == "too_many_attempts":
                        st.error(REASONS["too_many_attempts"])
                    else:
                        st.error("Phone number or PIN is not correct. If this is your first time, use the “First time (code)” tab.")
        with tab_pfirst:
            md(f'<div class="sub-title" style="text-align:center">{tr("parent_desc")}</div>')
            with st.form("parent_code_form"):
                auth_code = st.text_input(tr("enter_code"), max_chars=6, placeholder="123456")
                if st.form_submit_button(tr("connect"), type="primary", use_container_width=True):
                    result, reason = db.link_parent(auth_code, client_id=st.session_state.client_id, return_reason=True)
                    if result:
                        login_as(result["parent_id"], "parent"); st.rerun()
                    else:
                        st.error(REASONS.get(reason, "This code is invalid."))
    if st.button(tr("switch_role")):
        st.session_state.role = None; st.rerun()
    st.stop()


# ======================================================================================
#  PARENT EXPERIENCE
# ======================================================================================
pid = st.session_state.pid
if db.get_session(st.session_state.token) is None:  # session was deleted / parent record is gone
    logout()
parent, family = db.get_parent_and_family(pid)
PNAME = parent["name"] or "Ammi"

if st.session_state.role == "parent" and not db.parent_has_pin(pid):
    st.session_state.role = "parent_setpin"

if st.session_state.role == "parent_setpin":
    md(narrow_css(720))
    if urdu_mode:
        md(urdu_flow_css())
    PIN_ERRORS = {"bad_phone": "Please enter a phone number with at least 10 digits.",
                  "bad_pin": f"The PIN must be {db.PIN_MIN_LEN}–{db.PIN_MAX_LEN} digits (numbers only).",
                  "same_as_family": "This must be YOUR phone number, not your child's.",
                  "phone_taken": "Another parent already uses this phone number."}
    with st.container(key="card_parent_setpin"):
        md(f"""<div class="role-img sm">{ico("lock", 96)}</div><div class="page-title" style="text-align:center">{tr('set_pin_title')}</div>
          <div class="sub-title" style="text-align:center">{tr('set_pin_sub')}</div>""")
        st.write("")
        with st.form("parent_setpin_form"):
            sp_phone = st.text_input(tr("phone"), value=parent["phone"] or "", placeholder="03007654321")
            sp_pin = st.text_input(tr("pin"), type="password", max_chars=db.PIN_MAX_LEN)
            sp_pin2 = st.text_input(tr("pin2"), type="password", max_chars=db.PIN_MAX_LEN)
            if st.form_submit_button(tr("save_continue"), type="primary", use_container_width=True):
                if sp_pin != sp_pin2:
                    st.error("The two PINs are not the same.")
                else:
                    try:
                        db.set_parent_login(pid, sp_phone, sp_pin)
                        st.session_state.role = "parent"; st.rerun()
                    except ValueError as e:
                        st.error(PIN_ERRORS.get(str(e), "Could not save. Please try again."))
    if st.button(tr("logout"), key="setpin_logout"):
        logout()
    st.stop()

if st.session_state.role == "parent":
    md(narrow_css(880))
    if urdu_mode:
        md(urdu_flow_css())
    md(f"""<div style="display:flex;align-items:center;justify-content:space-between;padding:4px 0 18px">
      <div class="brand" style="color:#0B3D2E;font-size:20px;font-weight:800;display:flex;align-items:center;gap:11px"><span class="brand-mark">{ico('logo', 30)}</span> Parent Care</div>
      <span class="pill pill-green">Your companion is here</span></div>""")
    md(f"""<div class="parent-hero"><div class="eyebrow" style="color:#D1FAE5">ASSALAMUALAIKUM, {esc(PNAME.upper())}</div>
      <h2>{pu('hello')}</h2><p>{pu('sub')}</p></div>""")
    st.write("")
    flash_show()

    meds = db.get_medicines(pid)
    taken = sum(1 for m in meds if m["status"] == "Taken")
    progress = taken / len(meds) if meds else 0
    md(f"""<div class="card" style="display:flex;align-items:center;gap:20px">
      <div class="ring" style="--p:{progress*100:.0f}"><b>{round(progress*100)}%</b></div>
      <div><div class="eyebrow">{pu('routine')}</div>
      <div style="font-weight:800;font-size:19px;color:#0B3D2E;margin-top:3px">{pu('progress')}</div>
      <div class="small-muted" style="margin-top:3px;font-size:15px">{taken} / {len(meds)}</div></div></div>""")
    st.write("")

    # one big button per medicine that is still waiting for the parent's confirmation
    waiting = [m for m in meds if m["status"] != "Taken"]
    for m in sorted(waiting, key=lambda m: sort_key(m["time"])):
        label = f"{pu('taken_btn')} {m['name']} ({m['time']})"
        if st.button(label, use_container_width=True, key=f"tile_take_{m['id']}"):
            confirm_medicine(pid, m, PNAME)
            st.session_state.flash = ("success", "Shukriya! Aapki confirmation record ho gayi.")
            st.rerun()
    st.write("")

    b1, b2 = st.columns(2, gap="medium")
    with b1:
        if st.button(pu("unwell"), use_container_width=True, key="tile_unwell"):
            talk_to_companion(pid, pu("unwell_text"))
            st.session_state.flash = ("warning", "Aapke ghar walon ko inform kar diya gaya hai.")
            st.rerun()
    with b2:
        if st.button(pu("help"), use_container_width=True, key="tile_help"):
            talk_to_companion(pid, pu("help_text"))
            st.session_state.flash = ("error", f"Ghar walon ko urgent alert bhej diya gaya hai. Agar emergency hai to {os.getenv('EMERGENCY_NUMBER', '1122')} par call karein.")
            st.rerun()
    if st.button(pu("good"), use_container_width=True, key="tile_good"):
        talk_to_companion(pid, pu("good_text"))
        st.rerun()
    st.write("")

    with st.container(key="card_talk"):
        md(f'<div class="card-title" style="font-size:21px">{pu("talk")}</div><div class="small-muted">{pu("talk_sub")}</div>')
        md(f'<div style="padding:8px 0">{bubbles_html(pid, PNAME, limit=8, big=True)}</div>')
        reply_audio = st.session_state.get("last_reply_audio")
        if reply_audio and os.path.exists(reply_audio):
            st.audio(reply_audio)

        md("<div style='font-weight:700;font-size:15px;margin:10px 0 6px'>" + ico("mic", 26, True) + pu("voice") + "</div>")
        voice_audio = st.audio_input("Press to record your voice", key="parent_voice_input")
        if voice_audio is not None:
            data = voice_audio.getvalue()
            h = hashlib.md5(data).hexdigest()
            if st.session_state.get("voice_hash") != h:  # transcribe each recording only once
                st.session_state.voice_hash = h
                with st.spinner("Awaaz sun raha hoon…"):
                    st.session_state.voice_edit = voice.transcribe(data, filename="voice.wav") or ""
                st.session_state.voice_failed = not st.session_state.voice_edit
            if st.session_state.get("voice_failed"):
                st.info("Awaaz saaf samajh nahi aayi (or no GROQ_API_KEY). Please type your message below instead.")
            else:
                st.text_area("What I heard (you can correct it before sending)", key="voice_edit", height=80)
                st.button("Send voice message", key="send_voice", type="primary", use_container_width=True,
                          on_click=send_voice_message, args=(pid,))

        md("<div style='font-weight:700;font-size:15px;margin:14px 0 6px'>" + ico("chat", 26, True) + pu("text") + "</div>")
        with st.form("parent_chat_form", clear_on_submit=True):
            parent_msg = st.text_input("Message", placeholder=pu("placeholder"), label_visibility="collapsed")
            if st.form_submit_button(pu("send"), type="primary", use_container_width=True) and parent_msg.strip():
                talk_to_companion(pid, parent_msg.strip(), audio_reply=st.session_state.get("voice_replies", False))
                st.rerun()
        st.toggle("Read replies aloud / Jawab awaaz mein sunein", key="voice_replies")

    md('<div class="foot">A simple companion for your everyday routine.</div>')
    if st.button(tr("logout"), key="parent_logout"):
        logout()
    live_watch(pid)
    st.stop()


# ======================================================================================
#  FAMILY EXPERIENCE
# ======================================================================================
with st.sidebar:
    md('<div class="brand"><span class="brand-mark">' + ico("logo", 30) + '</span> Parent Care</div><div class="eyebrow" style="padding:0 6px 10px">CHILD / FAMILY WORKSPACE</div>')
    unread = db.get_unread_count(pid)
    nav_button(tr("dashboard"), ":material/dashboard:", "Dashboard")
    nav_button(tr("medicines"), ":material/medication:", "Medicines")
    nav_button(tr("history"), ":material/history:", "Check-in History")
    nav_button(tr("notifications") + (f"  ({unread})" if unread else ""), ":material/notifications:", "Notifications")
    nav_button(tr("chat"), ":material/chat:", "Parent Chat")
    nav_button(tr("profile"), ":material/person:", "Parent Profile")
    nav_button(tr("ml"), ":material/psychology:", "ML Insights")
    nav_button(tr("demo"), ":material/science:", "Demo Tools")
    md("<br>")
    md(f'<div class="side-card"><b>Live system</b><div>AI: {esc(ai_mode())}<br>Parent phone: {"connected" if parent["linked"] else "not linked yet"}</div></div>')
    st.write("")
    lang_side = st.selectbox(tr("language"), ["English", "اردو"], index=0 if st.session_state.app_language == "English" else 1, key="sidebar_language")
    if lang_side != st.session_state.app_language:
        set_language(lang_side); st.rerun()
    if st.button(tr("logout"), use_container_width=True, key="family_logout"):
        logout()

page = st.session_state.page
child_label = esc(family["name"] or "there")
parent_label = esc(PNAME)
flash_show()

# ------------------------------------------------------------------ DASHBOARD -----------------
if page == "Dashboard":
    meds = db.get_medicines(pid)
    cis = db.get_today_checkins(pid)
    notes_all = db.get_notifications(pid, limit=30)
    taken = sum(m["status"] == "Taken" for m in meds)
    skipped = sum(m["status"] == "Skipped" for m in meds)
    not_conf = sum(m["status"] == "Not confirmed" for m in meds)
    pending = sum(m["status"] == "Pending" for m in meds)
    overdue = sum(m["status"] == "Pending" and is_due(m["time"]) for m in meds)
    total_meds = len(meds)
    answered = sum(c["status"] == "Answered" for c in cis)
    unanswered = sum(c["status"] == "Unanswered" for c in cis)
    flagged = sum(c["status"] == "Answered" and c["needs_followup"] for c in cis)
    today_pct = round(taken / total_meds * 100) if total_meds else 0
    next_med = next((m for m in sorted(meds, key=lambda m: sort_key(m["time"])) if m["status"] == "Pending"), None)
    urgent_unread = [n for n in notes_all if n["urgent"] and not n["read"]]

    md(f"""<div style="display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:18px">
      <div><div class="eyebrow">YOUR FAMILY SPACE</div>
      <div class="page-title" style="font-size:36px">{day_greeting()}, {child_label}</div>
      <div class="sub-title">Here's how {parent_label}'s day is going.</div></div>
      <div class="date-chip"><div class="eyebrow">{datetime.now().strftime("%A").upper()}</div><b>{datetime.now().strftime("%d %B %Y")}</b></div></div>""")

    # one clear status banner (urgent beats everything)
    notes = []
    if unanswered:
        notes.append(f"{unanswered} check-in{'s' if unanswered != 1 else ''} waiting for a response")
    if overdue + not_conf:
        notes.append(f"{overdue + not_conf} medicine{'s' if overdue + not_conf != 1 else ''} not confirmed yet")
    if urgent_unread:
        md(f'<div class="status alert"><div class="s-ico">{ico("phone_missed", 34)}</div><div><div class="s-title">Urgent: please call {parent_label} now</div>'
           f'<div class="s-text">{esc(urgent_unread[0]["text"])}</div></div></div>')
    elif unanswered:
        md(f'<div class="status alert"><div class="s-ico">{ico("phone_missed", 34)}</div><div><div class="s-title">{parent_label} hasn’t answered a check-in</div>'
           f'<div class="s-text">{" · ".join(notes)}. A silence is not an emergency (they may be resting) but you may want to give a quick call.</div></div></div>')
    elif notes or flagged:
        md(f'<div class="status warn"><div class="s-ico">{ico("clock", 34)}</div><div><div class="s-title">A small follow-up may help</div>'
           f'<div class="s-text">{" · ".join(notes) or "Ammi mentioned something that needs a check-in."} A gentle nudge may help.</div></div></div>')
    else:
        md(f'<div class="status ok"><div class="s-ico">{ico("check", 34)}</div><div><div class="s-title">All good so far today</div>'
           f'<div class="s-text">Nothing needs your attention right now.</div></div></div>')
    st.write("")

    follow = unanswered + overdue + not_conf + flagged
    k1, k2, k3, k4 = st.columns(4, gap="medium")
    with k1:
        md(kpi(ico("pill", 30), "g", "Medicines confirmed", f"{taken}/{total_meds}", f"{today_pct}% of today's doses"))
    with k2:
        md(kpi(ico("chat", 30), "b", "Check-ins answered", f"{answered}/{len(cis)}", "Replies from " + parent_label))
    with k3:
        md(kpi(ico("bell" if follow else "check", 30), "r" if follow else "g", "Needs follow-up", follow if follow else "All clear", "Open items today" if follow else "Nothing waiting"))
    with k4:
        md(kpi(ico("clock" if next_med else "check", 30), "v" if next_med else "a", "Next medicine",
               esc(next_med["time"]) if next_med else "Done", esc(next_med["name"]) if next_med else "All doses handled"))
    st.write("")

    md('<div class="eyebrow">A QUICK LOOK</div><div class="section-title">Care at a glance</div>')
    c1, c2, c3 = st.columns([1, 1, 1.45], gap="medium")
    with c1:
        with st.container(key="card_chart_meds"):
            md('<div class="card-title">Medicine progress</div><div class="chart-caption fix">Doses confirmed by the parent today.</div>')
            donut([("Taken", taken, EMERALD), ("Pending", pending, AMBER), ("Not confirmed", not_conf, CORAL), ("Skipped", skipped, GREY)], f"{today_pct}%", "confirmed")
            legend([("Taken", taken, EMERALD), ("Pending", pending, AMBER), ("Not confirmed", not_conf, CORAL)])
    with c2:
        with st.container(key="card_chart_checkins"):
            md('<div class="card-title">Check-in responses</div><div class="chart-caption fix">How many of today\'s check-ins got a reply.</div>')
            donut([("Answered", answered, SKY), ("Waiting", unanswered, CORAL)], f"{answered}/{len(cis)}", "answered")
            legend([("Answered", answered, SKY), ("Waiting", unanswered, CORAL)])
    with c3:
        with st.container(key="card_chart_week"):
            md('<div class="card-title">This week’s medicine routine</div><div class="chart-caption fix">Share of doses confirmed each day, from the real history.</div>')
            week_chart(db.get_weekly_adherence(pid, meds=meds))
            legend([("All done", "", EMERALD), ("Mostly", "", AMBER), ("Needs care", "", CORAL)])
    st.write("")

    summary = db.get_daily_summary(pid)
    summary_lines = [l.lstrip("- ").strip() for l in summary["text"].splitlines()[1:]]
    md('<div class="eyebrow">AT A GLANCE</div><div class="section-title">Daily summary</div>')
    md('<div class="card" style="padding:14px 22px">' + "".join(
        f'<div class="row"><div class="row-ico g">{ico("check", 28)}</div><div class="row-main"><div class="row-title">{esc(l)}</div></div></div>'
        for l in summary_lines) + '</div>')
    st.write("")

    journal_col, routine_col = st.columns([1.2, 1], gap="large")
    with journal_col:
        md('<div class="eyebrow">THE STORY OF TODAY</div><div class="section-title">Today’s care journal</div>')
        items = [(c["time"], MT.period_of(c["time"]).capitalize() + " check-in",
                  c["response"] or "Waiting for a reply", "Unanswered" if c["status"] == "Unanswered" else ("Follow-up" if c["needs_followup"] else "Answered"), "chat") for c in cis]
        items += [(m["time"], m["name"], m["notes"] or "", m["status"], "pill") for m in meds]
        items.sort(key=lambda x: sort_key(x[0]))
        tone = {"Answered": "g", "Taken": "g", "Pending": "a", "Follow-up": "a", "Not confirmed": "a", "Unanswered": "r"}
        rows = "".join(
            f'<div class="row"><div class="row-ico {tone.get(s, "b")}">{ico(ic, 28)}</div><div class="row-main"><div class="row-title">{esc(t)}</div>'
            f'<div class="row-sub">{esc(d)}</div></div><div style="text-align:right"><div class="row-time">{esc(w)}</div><div style="margin-top:5px">{pill(s)}</div></div></div>'
            for w, t, d, s, ic in items) or '<div class="row-sub" style="padding:14px 0">Nothing yet today.</div>'
        md(f'<div class="card" style="padding:10px 22px">{rows}</div>')
        st.write("")
        if st.button("Open full check-in history  →", use_container_width=True):
            st.session_state.page = "Check-in History"; st.rerun()
    with routine_col:
        md('<div class="eyebrow">A STEADY ROUTINE</div><div class="section-title">Medicine schedule</div>')
        rows = "".join(
            f'<div class="row"><div class="row-ico {"g" if m["status"] == "Taken" else "a"}">{ico("check" if m["status"] == "Taken" else "clock", 28)}</div>'
            f'<div class="row-main"><div class="row-title">{esc(m["name"])}</div><div class="row-sub">{esc(m["time"])} · {esc(m["notes"] or m["frequency"])}</div></div>{pill(m["status"])}</div>'
            for m in sorted(meds, key=lambda m: sort_key(m["time"]))) or '<div class="row-sub" style="padding:14px 0">No medicines added yet.</div>'
        md(f'<div class="card" style="padding:10px 22px">{rows}</div>')
        st.write("")
        if st.button("Manage medicines  →", use_container_width=True, type="primary"):
            st.session_state.page = "Medicines"; st.rerun()

# ------------------------------------------------------------------ MEDICINES -----------------
elif page == "Medicines":
    header("CARE ROUTINE", "Medicine management", f"Manage {parent_label}'s medicine schedule. Only the parent can confirm a dose — you cannot mark it as taken.")
    left, right = st.columns([1.35, 1], gap="large")
    meds = sorted(db.get_medicines(pid), key=lambda m: sort_key(m["time"]))
    with left:
        with st.container(key="card_med_list"):
            md('<div class="card-title">Medicine schedule</div>')
            if not meds:
                st.info("No medicines have been added yet.")
            for m in meds:
                r1, r2 = st.columns([5, 1])
                with r1:
                    md(f'<div class="row"><div class="row-ico {"g" if m["status"] == "Taken" else "a"}">{ico("pill", 28)}</div>'
                       f'<div class="row-main"><div class="row-title">{esc(m["name"])}</div>'
                       f'<div class="row-sub">{esc(m["time"])} · {esc(m["frequency"])} · {esc(m["notes"] or "No extra instructions")}</div></div>'
                       f'<div style="text-align:right;max-width:190px">{pill(m["status"])}<div class="row-sub" style="font-size:12.5px;margin-top:5px">'
                       f'{"Confirmed by parent" if m["status"] == "Taken" else "Waiting for parent’s response"}</div></div></div>')
                with r2:
                    if st.button("Remove", key=f"del_{m['id']}"):
                        db.delete_medicine(m["id"], pid); st.rerun()
    with right:
        with st.container(key="card_add_med"):
            md('<div class="card-title">＋ Add a medicine</div>')
            with st.form("add_medicine", clear_on_submit=True):
                name = st.text_input("Medicine name", placeholder="e.g. Metformin 500 mg")
                med_time = st.selectbox("Reminder time", time_options(), index=time_options().index("9:00 AM"))
                manual_time = st.text_input("Or type the exact time yourself (optional)", placeholder="e.g. 7:45 AM or 21:15",
                                            help="If you type a time here, it is used instead of the list above.")
                freq_kind = st.selectbox("How often", ["Daily", "Weekdays (Mon–Fri)", "Weekends (Sat, Sun)", "Selected days"])
                days = st.multiselect("Days (only for 'Selected days')", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
                instruction = st.text_input("Instructions from the doctor (optional)", placeholder="After breakfast")
                st.caption("For twice-a-day medicines add two entries (e.g. 8:00 AM and 8:00 PM).")
                if st.form_submit_button("Add medicine", type="primary", use_container_width=True):
                    freq = {"Daily": "Daily", "Weekdays (Mon–Fri)": "Mon, Tue, Wed, Thu, Fri", "Weekends (Sat, Sun)": "Sat, Sun"}.get(freq_kind, ", ".join(days))
                    typed = manual_time.strip()
                    parsed = m4state.parse_clock(typed) if typed else None
                    if parsed:  # a typed time wins over the list; store it in the same style as the list ("7:45 AM")
                        med_time = datetime.combine(date.today(), parsed).strftime("%I:%M %p").lstrip("0")
                    if typed and not parsed:
                        st.error("I could not read that time. Please type it like 7:45 AM or 21:15.")
                    elif not name.strip():
                        st.error("Please enter a medicine name.")
                    elif not freq:
                        st.error("Please choose at least one day.")
                    else:
                        db.add_medicine(name.strip(), med_time, freq, instruction.strip(), pid)
                        st.session_state.flash = ("success", f"{name.strip()} added. The companion will remind {PNAME} at {med_time}.")
                        st.rerun()
        st.caption("The app never suggests or changes doses. You enter the schedule your doctor gave; the companion only reminds and records.")

# ------------------------------------------------------------------ HISTORY -------------------
elif page == "Check-in History":
    header("FAMILY ACTIVITY", "Check-in history", "A timeline of messages sent, parent responses and follow-ups.")
    allc = db.get_checkins(pid, limit=100)
    n_done = sum(c["status"] == "Answered" for c in allc)
    n_wait = sum(c["status"] == "Unanswered" for c in allc)
    n_flag = sum(c["needs_followup"] for c in allc)
    a, b, c = st.columns(3, gap="medium")
    with a:
        md(kpi(ico("check", 30), "g", "Answered", n_done, "Parent responded"))
    with b:
        md(kpi(ico("clock", 30), "r", "Unanswered", n_wait, "Follow-up may be needed"))
    with c:
        md(kpi(ico("chat", 30), "b", "Total check-ins", len(allc), f"{n_flag} flagged for follow-up"))
    st.write("")
    left, right = st.columns([1, 1.7], gap="large")
    with left:
        with st.container(key="card_hist_chart"):
            md('<div class="card-title">Response overview</div><div class="chart-caption">Answered vs. unanswered check-ins.</div>')
            donut([("Answered", n_done, SKY), ("Waiting", n_wait, CORAL)], f"{n_done}/{len(allc)}", "answered")
            legend([("Answered", n_done, SKY), ("Waiting", n_wait, CORAL)])
    with right:
        selected = st.selectbox("Filter activity", ["All check-ins", "Answered", "Unanswered", "Needs follow-up"])
        shown = 0
        for item in allc:
            if selected == "Answered" and item["status"] != "Answered":
                continue
            if selected == "Unanswered" and item["status"] != "Unanswered":
                continue
            if selected == "Needs follow-up" and not item["needs_followup"]:
                continue
            shown += 1
            edge = "#10B981" if item["status"] == "Answered" else "#F43F5E"
            day = str(item.get("created_at") or "")[:10]
            flag = pill("Follow-up") if item["needs_followup"] else ""
            md(f'<div class="card" style="margin-bottom:12px;border-left:6px solid {edge};padding:18px 22px"><div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start">'
               f'<div><div class="row-title" style="font-size:17px">{esc(MT.period_of(item["time"]).capitalize())} check-in</div><div class="row-sub">{esc(day)} · {esc(item["time"])}</div></div><div>{pill(item["status"])} {flag}</div></div>'
               f'<div class="small-muted" style="margin-top:10px"><b style="color:#10281D">Message:</b> {esc(item["message"])}</div>'
               f'<div class="small-muted"><b style="color:#10281D">Response:</b> {esc(item["response"] or "No response received")}</div></div>')
        if not shown:
            st.info("No check-ins match this filter yet.")
    with st.expander("Full conversation log (visible because your parent agreed to share it)"):
        md(f'<div style="padding:8px 0">{bubbles_html(pid, PNAME, limit=60) or "No messages yet."}</div>')

# ------------------------------------------------------------------ NOTIFICATIONS -------------
elif page == "Notifications":
    header("STAY INFORMED", "Notifications", "Updates that may need your attention. An unanswered message is never treated as an emergency on its own.")
    notes = db.get_notifications(pid, limit=60)
    unread = sum(not n["read"] for n in notes)
    a, b = st.columns([3, 1])
    with a:
        md(f'<span class="pill {"pill-red" if unread else "pill-green"}">{unread} unread update{"s" if unread != 1 else ""}</span>')
    with b:
        if st.button("Mark all as read", use_container_width=True):
            db.mark_all_notifications_read(pid); st.rerun()
    st.write("")
    if not notes:
        st.info("No notifications yet. You will see them here when a check-in is missed or your parent needs something.")
    for n in notes:
        info = n["type"] == "checkin_recovered"
        level = "Update" if info else ("Urgent" if n["urgent"] else "Needs attention")
        edge, bg = ("#10B981", "rgba(255,255,255,.88)") if info else ("#F43F5E", "linear-gradient(120deg,#FFF5F6,#fff)")
        dot = "" if n["read"] else '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#F43F5E;margin-left:8px"></span>'
        md(f'<div class="card" style="margin-bottom:6px;border-left:6px solid {edge};background:{bg};padding:18px 22px"><div style="display:flex;gap:14px;align-items:flex-start">'
           f'<div class="row-ico {"g" if info else "r"}">{ico("check" if info else "bell", 28)}</div><div style="flex:1"><div class="row-title">{esc(NOTE_TITLES.get(n["type"], "Update"))}{dot}</div>'
           f'<div class="row-sub">{esc(n["text"])}</div><div class="row-time" style="margin-top:6px">Today · {esc(n["time"])}</div></div>{pill(level)}</div></div>')
        if not n["read"] and st.button("Mark as read", key=f"read_{n['id']}"):
            db.mark_notification_read(n["id"], pid); st.rerun()

# ------------------------------------------------------------------ PARENT CHAT (read-only) -
elif page == "Parent Chat":
    header("PARENT COMPANION", "Parent chat", f"The conversation between {parent_label} and the companion. You can read it here, but only {parent_label} can talk to the companion.")
    with st.container(key="card_chat"):
        md('<div style="display:flex;align-items:center;gap:12px;border-bottom:1px dashed rgba(16,185,129,.3);padding-bottom:14px">'
           '<div class="row-ico g" style="padding:6px">' + ico("logo", 32) + '</div><div><div class="row-title">Companion</div>'
           f'<div class="row-sub">Online · {esc(ai_mode())} · view only</div></div></div>')
        md(f'<div style="padding:12px 0;min-height:260px">{bubbles_html(pid, PNAME, limit=40) or "<div class=row-sub>No messages yet.</div>"}</div>')
        st.caption(f"View only. The companion talks only with {PNAME}. If you want to say something, call or message them directly.")
    st.info("Safety rules: the companion never diagnoses, never suggests doses, and never marks a medicine as taken unless the parent clearly says so.")

# ------------------------------------------------------------------ PARENT PROFILE ------------
elif page == "Parent Profile":
    header("FAMILY SETTINGS", "Parent profile", "Details, check-in times and the connection to your parent's phone.")
    a, b = st.columns(2, gap="large")
    with a:
        with st.container(key="card_profile"):
            md('<div style="display:flex;align-items:center;gap:14px;margin-bottom:6px"><div class="row-ico g" style="width:56px;height:56px;border-radius:50%;padding:0;overflow:hidden;background:#fff">' + ico("role_parent", 56) + '</div>'
               '<div class="card-title" style="margin:0">Parent information</div></div>')
            methods = ["In-app chat", "WhatsApp", "Telegram"]
            with st.form("profile"):
                p_name = st.text_input("Parent's name", value=parent["name"])
                p_phone = st.text_input("Parent's phone number", value=parent["phone"])
                p_method = st.selectbox("Preferred communication", methods, index=methods.index(parent["method"]) if parent["method"] in methods else 0)
                opts = time_options()
                p_times = st.multiselect("Daily check-in times", sorted(set(opts) | set(parent["checkin_times"]), key=sort_key), default=parent["checkin_times"])
                st.markdown("**Your details**")
                f_name = st.text_input("Your name", value=family["name"])
                f_phone = st.text_input("Your phone number", value=family["phone"])
                if st.form_submit_button("Save profile", type="primary"):
                    try:
                        db.update_profile(pid, family={"name": f_name.strip(), "phone": f_phone.strip()},
                                          parent={"name": p_name.strip(), "phone": p_phone.strip(), "method": p_method, "checkin_times": p_times})
                        st.session_state.flash = ("success", "Profile saved. The new check-in times are used from now on.")
                        st.rerun()
                    except db.FamilyExistsError as e:
                        st.error(str(e))
    with b:
        with st.container(key="card_checkin_prefs"):
            md('<div class="card-title">Phone connection</div>')
            info = db.get_link_code_info(pid)
            if parent["linked"]:
                md(f'<div class="row"><div class="row-ico g">{ico("check", 28)}</div><div class="row-main"><div class="row-title">{parent_label}\'s phone is connected</div>'
                   f'<div class="row-sub">Messages, voice notes and confirmations flow into this dashboard.</div></div></div>')
            else:
                md(f'<div class="row"><div class="row-ico a">{ico("link", 28)}</div><div class="row-main"><div class="row-title">Not connected yet</div>'
                   f'<div class="row-sub">Give {parent_label} the 6-digit code below.</div></div></div>')
            if info and info["valid"]:
                md(f'<div class="digit-row">{"".join(f"<span class=digit>{esc(d)}</span>" for d in info["code"])}</div><div class="notice">{tr("expires")}</div>')
            c1, c2 = st.columns(2)
            if c1.button("New link code", use_container_width=True):
                db.regenerate_link_code(pid); st.rerun()
            if parent["linked"] and c2.button("Disconnect phone", use_container_width=True):
                db.unlink_parent(pid)
                st.session_state.flash = ("warning", "The parent's phone was disconnected. A fresh code was generated.")
                st.rerun()

# ------------------------------------------------------------------ ML INSIGHTS ---------------
elif page == "ML Insights":
    from ml import page as ml_page
    ml_page.render(db, pid, PNAME, header, md)

# ------------------------------------------------------------------ DEMO TOOLS ----------------
elif page == "Demo Tools":
    header("PRESENTATION", "Demo tools", "Show the whole story live without waiting for the clock. Everything below uses the real automation engine.")
    mode_ok = bool(os.getenv("GROQ_API_KEY"))
    s1, s2, s3, s4 = st.columns(4, gap="medium")
    with s1:
        md(kpi(ico("chat", 30), "g" if mode_ok else "a", "AI engine", "Groq" if mode_ok else "Backup", "Urdu LLM" if mode_ok else "keyword rules"))
    with s2:
        md(kpi(ico("mic", 30), "g" if mode_ok else "a", "Voice notes", "Ready" if mode_ok else "Needs key", "Whisper speech-to-text"))
    with s3:
        from member4 import telegram_bot, whatsapp
        md(kpi(ico("link", 30), "g" if telegram_bot.configured() else "b", "Telegram", "On" if telegram_bot.configured() else "Off", "optional channel"))
    with s4:
        md(kpi(ico("bell", 30), "g" if whatsapp.configured() else "b", "WhatsApp", "On" if whatsapp.configured() else "Off", "optional channel"))
    st.write("")

    left, right = st.columns(2, gap="large")
    now = datetime.now()
    with left:
        with st.container(key="card_demo_a"):
            md('<div class="card-title">1 · Make the companion talk first</div>')
            if st.button("Send a check-in now", use_container_width=True):
                label = now.strftime("%I:%M %p").lstrip("0")
                text = MT.checkin(PNAME, MT.period_of(label))
                cid = db.create_checkin(text, pid)
                m4state.claim(pid, "ci_sent", cid, "", at=now, data=label)
                messaging.send_to_parent(text, pid)
                st.session_state.flash = ("success", "Check-in sent. Open the parent phone to answer it, or stay silent to see the alerts.")
                st.rerun()
            pend = [m for m in db.get_medicines(pid) if m["status"] in ("Pending", "Not confirmed")]
            if st.button("Send a medicine reminder now", use_container_width=True, disabled=not pend):
                m = pend[0]
                m4state.set_event(pid, "med_remind", m["id"], now.strftime("%Y-%m-%d"), at=now, data=m["time"])
                messaging.send_to_parent(MT.med_reminder(PNAME, m["name"], m["time"], m["notes"]), pid)
                st.session_state.flash = ("success", f"Reminder for {m['name']} sent.")
                st.rerun()
            if not pend:
                st.caption("Add a medicine (or all are already taken) to use the reminder button.")
        st.write("")
        with st.container(key="card_demo_b"):
            md('<div class="card-title">2 · Fast-forward the silence</div>')
            st.caption("The parent does not answer. Jump ahead and watch the gentle ladder: follow-up message first, family alert later.")
            f1, f2 = st.columns(2)
            jump = None
            if f1.button(f"⏩ +{int(cfg.checkin_followup_min) + 1} min", use_container_width=True):
                jump = cfg.checkin_followup_min + 1
            if f2.button(f"⏩ +{int(cfg.checkin_alert_min) + 1} min", use_container_width=True):
                jump = cfg.checkin_alert_min + 1
            if jump:
                acts = automation.tick(now=datetime.now() + timedelta(minutes=jump), parent_ids=[pid])
                st.session_state.flash = ("success", "Automation did: " + (" · ".join(acts) if acts else "nothing was due"))
                st.rerun()
    with right:
        with st.container(key="card_demo_d"):
            md('<div class="card-title">3 · Reset</div>')
            if os.getenv("ALLOW_DEMO_RESET", "").lower() in ("1", "true", "yes"):
                ok = st.checkbox("I understand this erases ALL families' data and loads the demo family")
                if st.button("Reload demo data", use_container_width=True, disabled=not ok):
                    db.seed_demo_data()
                    logout()
            else:
                st.caption("Reset is switched off on this server so one family can never erase another family's data.")

md('<div class="foot">PARENT CARE COMPANION · ONE COMPANION FOR PARENTS · ONE LESS WORRY FOR FAMILIES</div>')
live_watch(pid)