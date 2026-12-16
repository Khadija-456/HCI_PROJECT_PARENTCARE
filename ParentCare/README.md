# Parent Care Companion
*One companion for parents. One less worry for families.*

All four members' work in **one** project. One command starts everything.

```bash
pip install -r requirements.txt
cp .env.example .env          # add GROQ_API_KEY (free) - the app also works without it
python db.py --seed           # optional: fictional demo family  (phone 03001234567 / password demo123)
streamlit run app.py
```

Open the link on the **family phone/laptop** and log in. Open the same link on a **second device or browser window**,
choose *I am the Parent* and type the 6-digit code from the family's *Parent Profile* page. Both screens now share one database
and refresh themselves every 5 seconds.

## How the four parts connect

```
 PARENT phone (app.py)                                   FAMILY phone (app.py)
   big buttons / text / voice                              dashboard, medicines, alerts
        |                                                        ^
        v                                                        |
 member4.inbound.handle_for_parent  -->  ai_agent.get_ai_reply   |   (Member 3: Urdu understanding + safety layer)
        |                                     |                  |
        |                                     v                  |
        +-------------------------->   db.py (Member 2, SQLite)  -+
                                              ^
                                              |
   member4 scheduler (every 30 s)  -----------+   reminders, check-ins, follow-up ladder, family alerts
   (APScheduler, started once by app.py)          voice (Whisper), Telegram / WhatsApp (optional)
```

| File | Owner | Role |
|---|---|---|
| `app.py`, `theme.py`, `icons.py`, `assets/` | Member 1 | Screens. Now reads/writes the real database, AI and scheduler |
| `db.py` | Member 2 | The only place with SQL |
| `ai_agent.py` | Member 3 | Understands Urdu / Roman Urdu / English, decides what to record |
| `member4/` | Member 4 | Scheduler, reminders, follow-ups, alerts, voice, Telegram, WhatsApp |

## Tests (no API key or internet needed)

```bash
python -m pytest -q        # 90+ tests: database, scheduler, AI safety layer, and the full two-phone app flow
python integration_check.py   # 58 checks: AI + database + scheduler on 13 typical parent messages
```

## What to read next
* `docs/DEMO_SCRIPT.md` - the 5-minute live demo, judge questions, and the pre-demo checklist
* `docs/CHANGES.md` - what was broken, what was fixed, what was added during integration
* `docs/ML_INSIGHTS.md` - the machine-learning page: risk model, anomaly detection, mood classifier
* `docs/MEMBER4_AUTOMATION.md` - Telegram / WhatsApp setup and timing settings
