# Parent Care Companion — Member 3: AI Agent

This folder contains the AI conversation module prepared for Member 1's frontend and Member 2's database.

## Included files

```text
ParentCare_Companion_Member3/
├── ai_agent.py              # Main AI agent; frontend entry point
├── demo.py                  # Small live API demo
├── requirements.txt         # Python dependency
├── .env.example             # Environment-variable template (no real key)
├── README.md                # Setup and integration instructions
├── DATABASE_COMPATIBILITY.md# How this module connects to Member 2's db.py
└── tests/
    └── test_business_rules.py # Offline tests; no API key required
```

**Important:** `db.py` is Member 2's shared database implementation. It is intentionally not replaced or duplicated in this package. Put the latest team-approved `db.py` in the same folder as `ai_agent.py` before running the integrated application.

## 1. Install

```bash
python -m pip install -r requirements.txt
```

## 2. Configure the Groq API key

Set `GROQ_API_KEY` as an environment variable, or use Colab Secrets with the exact name `GROQ_API_KEY`.

Do not put the real key in this folder, commit it to GitHub, or share it in screenshots.

Windows PowerShell (current terminal only):

```powershell
$env:GROQ_API_KEY="YOUR_GROQ_API_KEY"
```

Google Colab: open the Secrets panel, add `GROQ_API_KEY`, and allow notebook access.

## 3. Put the database file beside the AI agent

The folder should contain:

```text
ai_agent.py
 db.py        # Copy the latest file from Member 2
```

The AI agent imports `db.py` automatically when it is available. The database module must expose `apply_ai_result(...)`; the tested team version also provides functions such as `get_latest_unanswered_checkin(...)` and `find_medicine_for_now(...)`.

## 4. Run a quick demo

```bash
python demo.py
```

Or call the frontend function directly:

```python
from ai_agent import get_ai_reply

reply_text = get_ai_reply("Maine apni dawa le li hai", parent_id=1)
print(reply_text)
```

`get_ai_reply(parent_text, parent_id=None)` returns a reply string. Pass the correct registered `parent_id` when database integration is enabled.

## 5. Run offline tests

These tests validate deterministic business-rule normalization and JSON extraction. They do not call Groq and do not require an API key.

```bash
python -m unittest discover -s tests -v
```

## Tested project behaviour

The team tested these flows in Colab:

- Urdu, Roman Urdu, and English conversation
- Medicine intents: taken, not taken, later, and skipped
- Well-being, feeling unwell, help request, meal confirmation, general conversation, and unclear input
- Check-in response storage and follow-up flag storage
- Family notification creation, including urgent help-request notifications
- Medicine record update from `Pending` to `Taken`
- Chat history persistence

The earlier notebook's 29 predefined regression examples passed. This is a result for those test examples only, not a guarantee of real-world or clinical accuracy.

## Safety and scope

This is a hackathon demonstration, not a medical device. The agent must not diagnose, prescribe, recommend dosage changes, or provide treatment instructions. Actual reminder scheduling and delivery of WhatsApp/SMS/voice notifications belong to Member 4. The frontend/dashboard belongs to Member 1; database implementation belongs to Member 2.
