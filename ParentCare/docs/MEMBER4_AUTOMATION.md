# Member 4 - Automation, Voice and Notifications

The companion **talks first** (medicine reminders + daily check-ins), **notices silence**
(follow-up, then family alert) and **understands voice notes**.

```
 every 30 s  ->  tick()  ->  "what is due right now?"
                  |-- medicine time reached      -> reminder to parent
                  |-- check-in time reached      -> friendly check-in to parent
                  |-- no answer after 30 min     -> gentle follow-up to parent
                  |-- no answer after 60 min     -> alert on the family dashboard (never "emergency")
                  |-- medicine still Pending     -> follow-up (20 min) -> 'Not confirmed' + alert (45 min)
                  '-- AI said "later"            -> ask again 30 min after the parent's reply
```

## Quick start (2 minutes)

```bash
pip install -r requirements.txt
python -m pytest tests -q          # 45 tests, all use a throw-away database
python demo_member4.py             # a whole simulated day in ~1 second
python demo_member4.py --live      # real clock, ~60 s, real background scheduler
python try_it.py                   # YOU are the mother: type replies, see alerts live (no frontend needed)
python integration_check.py        # tests Member 3's AI + Member 2's db + my alerts together (13 messages)
python check_telegram.py           # step-by-step Telegram setup checker
python -m member4.telegram_run     # Telegram bot + reminders, all in one (leave running)
python check_whatsapp.py           # step-by-step WhatsApp setup checker (add your number, then the ngrok link)
```

Put `db.py` (Member 2) in the same folder as `member4/`. Nothing else is needed.

## Files

| File | What it does |
|---|---|
| `member4/automation.py` | **The brain of my part.** `tick()` and the six steps. |
| `member4/scheduler.py` | APScheduler: calls `tick()` every 30 s. `ensure_running()` is safe to call many times. |
| `member4/messaging.py` | `send_to_parent()` and `notify_family()` - the only two ways the system speaks. |
| `member4/templates.py` | Every automatic message (Roman Urdu to parent, English to family). Edit wording here. |
| `member4/config.py` | All timings. Change with `.env` e.g. `M4_CHECKIN_ALERT_MIN=5`. |
| `member4/state.py` | My own memory table `m4_events` so nothing is sent twice (survives restarts). |
| `member4/voice.py` | Voice note -> text (Whisper via Groq), text -> voice (gTTS). Fails soft. |
| `member4/inbound.py` | One entry point for a message from the parent (text or voice). |
| `member4/whatsapp.py`, `webhook.py` | WhatsApp Cloud API send/receive (optional). |
| `member4/fallback_ai.py` | Tiny keyword stand-in for Member 3's AI (testing + backup if the API is down). |
| `demo_member4.py` | Fast-forward and live demo. Uses its own `demo_member4.db`. |

## How each teammate plugs in

**Member 1 (dashboard)** - add at the top of `app.py`:
```python
from member4.scheduler import ensure_running
ensure_running()        # safe on every Streamlit rerun; starts the reminders once
```
Show `db.get_notifications()`. My alert types: `missed_checkin`, `medicine_unconfirmed`,
`many_missed_checkins` (the only `urgent=True` one), `checkin_recovered` (good news, info only).
Status words are exactly the agreed ones: `Taken / Pending / Not confirmed / Skipped`, `Answered / Unanswered`.

**Member 2 (database)** - I only use your public functions, plus three tiny *read-only* queries
and my own table `m4_events` in the same file. If you ever drop tables, `db.reset_db()` is fine:
I notice the reset and clear my memory. Nice-to-have (not required): `created_at` inside `get_checkins()`.

**Member 3 (AI)** - three small things make everything connect:
1. Put your function in `ai_agent.py` as `get_ai_reply(parent_text, parent_id=None)`
   (or set `M4_AI_FUNC=yourmodule:yourfunction`). The `parent_id` argument is optional.
2. Save results with `db.apply_ai_result(result, parent_text, med_id=..., checkin_id=...)` where
   `med_id = db.find_medicine_for_now()["id"]` and `checkin_id = db.get_latest_unanswered_checkin()["id"]`.
   That is what stops my follow-up ladder when the parent answers.
3. Return `needs_followup: true` for "later" and "not well" - I use it to ask again after 30 min.
   Voice notes arrive as **Urdu script** from Whisper (`ہاں بیٹا، دوا لے لی`) - test your prompt with it.

## What the safety rules look like in code

* A reminder never marks anything `Taken`. Only the parent's own confirmation does (`Pending` -> `Taken` via Member 3).
* One silence is never an emergency: follow-up first, family alert later, alert text is calm
  ("Please contact them to make sure everything is okay").
* `Not confirmed` means "we asked twice, no answer", and the alert says so.
* If the parent sends *any* message after a check-in, the check-in counts as answered (no false alarm).
* Only the registered parent's phone number is answered on WhatsApp; unknown numbers are ignored.
* The app was off at 9:00? It still sends until 9:15, never hours later.
* Nothing in `templates.py` diagnoses, advises a dose or schedule.

## WhatsApp (optional - the in-app chat works without it)

1. Meta developer account -> create app -> add **WhatsApp** -> note the *temporary token* and *Phone number ID*.
2. Add the parent's phone as a test recipient. **The parent must message the bot first** (24-hour rule).
3. `.env`:
   ```
   WHATSAPP_TOKEN=...
   WHATSAPP_PHONE_NUMBER_ID=...
   WHATSAPP_VERIFY_TOKEN=any-secret-word
   GROQ_API_KEY=...            # for voice notes
   ```
4. `uvicorn member4.webhook:app --port 8000` and `ngrok http 8000`, then paste
   `https://<ngrok-url>/webhook` and your verify token in Meta -> WhatsApp -> Configuration; subscribe to **messages**.
5. In the app, set the parent's method to `WhatsApp`.

I could not test against Meta's live servers (needs your tokens). The webhook parsing, verification and the
message flow are tested with simulated payloads; the first real message is the real test.

## Telegram (recommended: free, token never expires, no ngrok)

1. Telegram -> **@BotFather** -> `/newbot` -> pick a name and a username ending in `bot` -> copy the token.
2. `.env`:  `TELEGRAM_BOT_TOKEN=123456:ABC...`
3. `python check_telegram.py` (tells you what is missing), then `python -m member4.telegram_run` (leave it open).
4. **Parent's phone:** open the bot link it prints, press Start, send the 6-digit **link code**
   (the family screen shows it; `python db.py --seed` and the runner also print it; it works once, for 24 hours).
5. **Family phone:** send the bot `/family <your phone> <your password>` (demo: `/family 03001234567 demo123`).
   The bot deletes that message so the password does not stay in the chat.
   For a demo with ONE phone, do steps 4 and 5 from the same chat.
6. Now reminders, check-ins, follow-ups and family alerts arrive on Telegram, and the parent can answer with text
   or a voice note. Family can send `/status` for today's summary and `/unlink` to disconnect.

Safety: only private chats are answered, an unlinked chat never reaches the AI, the family login is limited to
5 wrong tries per 10 minutes. If Member 2 re-seeds the database the Telegram links are cleared: link again.

## Family alerts: app only (default)

Family alerts are saved as dashboard notifications (`db.get_notifications()`) and **nothing is sent to anyone's phone**.
To also push them to the family's WhatsApp/Telegram, set `M4_FAMILY_ALERTS_APP_ONLY=false` in `.env`.
This switch only affects alerts to the family. Messages to the parent still use the parent's channel.

## Voice

* Speech-to-text: `voice.transcribe(path_or_bytes)` -> text or `None`. Needs `GROQ_API_KEY`.
* Text-to-speech: `voice.speak(text)` -> mp3 path. Urdu script uses a real Urdu voice; Roman Urdu is read
  by an Indian-English voice (understandable, not perfect). Turn on voice replies with `M4_VOICE_REPLIES=true`.
* For the stage: `voice.process_voice_message(audio, get_ai_reply)` returns the **transcript** so the screen can
  show it and a human can correct it (backup plan for wrong Urdu recognition).
* Not tested with real Urdu audio here (no key / microphone in my environment). **Test it with your own voice before Friday.**

## Tuning for the live presentation

`python demo_member4.py --live` shows the full escalation in ~60 s. In your own app, set in `.env`:
```
M4_CHECKIN_FOLLOWUP_MIN=0.5
M4_CHECKIN_ALERT_MIN=1
M4_MED_FOLLOWUP_MIN=0.5
M4_MED_ALERT_MIN=1
M4_TICK_SECONDS=5
```
Then set a medicine time one minute from now. (Backup plan from the document: "demonstrate scheduling with controlled test times".)

## Known limits (honest list)

* Server local time is used; run it on a machine with the right clock/timezone.
* "Frequency" understands `Daily` and weekday lists (`Mon, Wed, Fri`); other wording is treated as daily.
* One reminder per medicine per day (one time field in Member 2's table).
* The keyword stand-in AI is only for testing; judge the real AI by Member 3's tests.
* In the demo, Member 2's `get_daily_summary()` prints the real clock time in its "Follow-up required" line
  because the demo fakes the clock; in real use it is correct.

## Questions judges may ask

* **What if the parent is just asleep?** Gradual ladder: follow-up first, then a calm alert, one urgent message only after 3 misses in a day.
* **Can it send medicine twice / spam?** No - every action is recorded once in `m4_events` (tested, also across restarts).
* **What if WhatsApp / voice / the AI API fails?** Each fails soft to the in-app text chat; the AI has a keyword stand-in.
* **Does it decide medicines?** No. Family enters schedules; the parent confirms; the system only records and reminds.
* **Privacy?** Only the registered parent's number is answered; family alerts go only to the registered family contact.
