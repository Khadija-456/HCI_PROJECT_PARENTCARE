# Demo script (5 minutes) + judge Q&A

## Before you go on stage (do all of these)
- [ ] `GROQ_API_KEY` in `.env`; run `python demo.py`-style check: type "Haan beta, dawa le li" in *Parent Chat* and confirm the sidebar says **Groq AI**.
- [ ] **Test voice with a real Urdu voice note on the demo laptop** (nobody has tested Whisper with real audio yet). If it fails, the screen shows the type-instead fallback; rehearse that too.
- [ ] `python db.py --seed`, then open two windows: family (log in 03001234567 / demo123) and parent (link code from *Parent Profile* -> *New link code*).
- [ ] Optional: uncomment the live-demo timings in `.env`, or use the Demo Tools fast-forward buttons.
- [ ] Record a 60-second screen video as the backup if Wi-Fi dies. `python -m pytest -q` passes offline: the app itself needs no internet except Groq.

## The story (matches Scenes 1-6 of the project document)
1. **Add a parent** - register on the family window: name, parent, check-in times, consent tick. Show the 6-digit code; type it in the parent window. *"Works once, 24 h, rate-limited."*
2. **Medicine reminder** - *Demo Tools -> Send a medicine reminder now*. Parent window shows the Roman-Urdu reminder within 5 s.
3. **AI conversation** - parent records a voice note "Haan beta, maine dawa le li hai". Show the **transcript**, press send. Family dashboard flips to *Taken* by itself.
4. **Missed check-in** - *Send a check-in now*, parent stays silent, press **+31 min** (gentle follow-up appears in the parent chat) then **+61 min**.
5. **Family alert** - red banner and notification: "has not responded... please contact them". Say: *"A missed message is never called an emergency on its own."*
6. **Safety moment (30 s, the one judges remember)** - in *Demo Tools -> Safety demo* press "my chest hurts": urgent alert + points to 1122, no diagnosis. Then "maybe I took it": the medicine stays *Pending*.
7. Finish on the dashboard: 7-day chart, daily summary, vision line.

## Likely judge questions
* **What if the parent is asleep?** Gradual ladder: follow-up at 30 min, a calm alert at 60, one stronger message only after 3 misses in a day.
* **Does it give medical advice?** No: never diagnoses, never sets doses (no dose field exists), only the parent can mark *Taken*.
* **What if the AI or internet fails?** Keyword backup keeps reminders, confirmations and *help* alerts working; tested offline.
* **Can the AI be wrong?** Yes, so: safety cross-checks the LLM cannot override, "maybe" never counts as taken, the voice transcript is editable.
* **Privacy?** Consent tick, one-time code, only the registered number is answered on WhatsApp, family alerts only to the registered family.
* **How is it different from a reminder app?** Conversation in Urdu + silence detection + family loop in one system.
* **What is not done?** Honest list: server clock/time zone is used; one reminder time per medicine entry; Roman Urdu is spoken by an Indian-English voice; the AI has been tested on ~30 phrases, not clinically.
