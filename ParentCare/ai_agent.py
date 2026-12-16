"""Parent Care Companion - AI Agent & Urdu Conversation module (Member 3).

Public integration function for the frontend:
    get_ai_reply(parent_text, parent_id=None) -> str

Supports Urdu, Roman Urdu, and English. Uses Groq and optionally saves the
conversation/results through Member 2's db.py module if it is available.
"""

import json
import os
import re

try:
    from groq import Groq
except ImportError:
    Groq = None

try:
    import db
except ImportError:
    db = None

try:  # keyword brain: used ONLY when the LLM is unreachable (no key / no internet / rate limit)
    from member4 import fallback_ai
except ImportError:
    fallback_ai = None

EMERGENCY_NUMBER = os.getenv("EMERGENCY_NUMBER", "1122")  # Rescue 1122 (Pakistan); change for other countries

MODEL_NAME = "openai/gpt-oss-120b"

SYSTEM_PROMPT = """
You are Parent Care Companion, a warm, respectful, simple conversational companion
for elderly parents. Reply in the language the parent used: Urdu, Roman Urdu, or English.
Keep replies short, kind, and easy to understand. Do not sound robotic.

You must classify the message into exactly one intent:
medicine_taken, medicine_not_taken, medicine_later, medicine_skipped,
wellbeing_ok, feeling_unwell, help_requested, meal_confirmed,
general_conversation, unclear.

Return ONLY a valid JSON object with these keys:
intent, medicine_status, checkin_status, needs_followup, alert_family,
alert_reason, reply.

Rules:
- medicine_taken: medicine_status="taken", checkin_status="completed",
  needs_followup=false, alert_family=false.
- medicine_not_taken: medicine_status="not_taken", checkin_status="completed",
  needs_followup=false, alert_family=false.
- medicine_later: medicine_status="pending", checkin_status="needs_followup",
  needs_followup=true, alert_family=false. Say kindly that you can remind them later.
- medicine_skipped: medicine_status="skipped", checkin_status="completed",
  needs_followup=false, alert_family=false.
- wellbeing_ok: medicine_status=null, checkin_status="completed",
  needs_followup=false, alert_family=false.
- feeling_unwell: medicine_status=null, checkin_status="completed",
  needs_followup=true, alert_family=true. Respond empathetically and encourage contacting
  a trusted family member/caregiver. Do not diagnose.
- help_requested: medicine_status=null, checkin_status="completed",
  needs_followup=true, alert_family=true. Tell them you will alert family/caregiver,
  but do not claim an alert was actually sent unless the system confirms it.
- meal_confirmed: medicine_status=null, checkin_status="completed",
  needs_followup=false, alert_family=false.
- general_conversation: medicine_status=null, checkin_status="completed",
  needs_followup=false, alert_family=false.
- unclear: medicine_status=null, checkin_status="completed",
  needs_followup=true, alert_family=false. Ask one simple clarification.

If medicine-taking is uncertain (e.g. "maybe I took it"), do not assume taken;
set medicine_status=null and intent="unclear" or ask a clarification.
Never diagnose, prescribe, recommend changing dosage, or suggest treatments/home remedies.
For severe symptoms or immediate danger, advise contacting local emergency services and
getting a nearby trusted person immediately.
""".strip()



# --------------------------------------------------------------------------
# SAFETY LAYER (runs BEFORE and AFTER the LLM, so a model mistake or an API
# outage can never hide a possible emergency from the family).
# It never diagnoses; it only notices words and tells the family + points to help.
# --------------------------------------------------------------------------
_RED_FLAGS = [
    "seene mein dard", "seene me dard", "chest pain", "heart attack", "dil ka daura", "dil ka dora",
    "saans nahi", "saans lene", "saans phool", "can't breathe", "cannot breathe", "behosh", "bay hosh",
    "gir gai", "gir gayi", "gir gaya", "gir pari", "gir padi", "girne", "khoon", "unconscious", "emergency",
    "سینے میں درد", "سانس", "بے ہوش", "گر گئی", "گر گیا", "گر گئے", "خون", "دل کا دورہ",
]
_UNCERTAIN = ["shayad", "pata nahi", "yaad nahi", "maybe", "not sure", "i think", "lagta hai", "شاید", "پتہ نہیں", "یاد نہیں"]
_URDU_SCRIPT = re.compile(r"[\u0600-\u06FF]")


def _clean(text):
    return " ".join(re.sub(r"[^\w\s\u0600-\u06FF']", " ", str(text or "").lower()).split())


def detect_red_flag(text):
    """True if the message mentions a possible emergency (chest pain, fall, cannot breathe ...)."""
    t = _clean(text)
    return any(flag in t for flag in _RED_FLAGS)


def is_uncertain(text):
    t = _clean(text)
    return any(w in t for w in _UNCERTAIN)


def emergency_result(parent_text):
    """Deterministic result for a possible emergency: urgent family alert + calm, safe reply."""
    if _URDU_SCRIPT.search(parent_text or ""):
        reply = (f"مجھے فکر ہو رہی ہے۔ میں ابھی گھر والوں کو اطلاع دے رہا ہوں۔ اگر تکلیف زیادہ ہے "
                 f"تو فوراً {EMERGENCY_NUMBER} پر کال کریں یا کسی قریبی شخص کو بلائیں۔")
    else:
        reply = (f"Mujhe aapki fikar ho rahi hai. Main abhi ghar walon ko inform kar raha hoon. "
                 f"Agar takleef zyada hai to foran {EMERGENCY_NUMBER} par call karein ya kisi qareebi insaan ko bulayein.")
    return {
        "intent": "help_requested", "medicine_status": None, "checkin_status": "completed",
        "needs_followup": True, "alert_family": True,
        "alert_reason": ("URGENT: " + "the parent's message may describe an emergency "
                         f"(\"{(parent_text or '').strip()[:120]}\"). Please call them right now."),
        "reply": reply, "source": "safety_rule",
    }


def keyword_result(parent_text):
    """Backup brain (no internet / no API key). Same JSON contract as the LLM."""
    if fallback_ai is None:
        return safe_fallback_response()
    result = fallback_ai.analyse(parent_text)
    result["source"] = "keyword_fallback"
    return apply_business_rules(result)


def safe_fallback_response():
    """Safe structured result when the model/API fails."""
    return {
        "intent": "unclear",
        "medicine_status": None,
        "checkin_status": "completed",
        "needs_followup": True,
        "alert_family": False,
        "alert_reason": "",
        "reply": "I’m sorry, I didn’t quite understand. Could you please tell me again?",
    }


def _get_client():
    if Groq is None:
        raise ImportError("Groq library not installed. Run: !pip install groq")
    api_key = os.getenv("GROQ_API_KEY")
    # Colab Secret support, if available; never print the key.
    if not api_key:
        try:
            from google.colab import userdata
            api_key = userdata.get("GROQ_API_KEY")
        except Exception:
            api_key = None
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing. Add it to Colab Secrets or environment variables.")
    return Groq(api_key=api_key)


def _extract_json(text):
    text = (text or "").strip()
    # Remove optional fenced code block markers.
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise ValueError("AI response did not contain valid JSON")


def apply_business_rules(result):
    """Normalize fields and enforce intent-specific statuses/flags."""
    intent = result.get("intent", "unclear")
    allowed = {
        "medicine_taken", "medicine_not_taken", "medicine_later", "medicine_skipped",
        "wellbeing_ok", "feeling_unwell", "help_requested", "meal_confirmed",
        "general_conversation", "unclear",
    }
    if intent not in allowed:
        intent = "unclear"
    result["intent"] = intent

    rules = {
        "medicine_taken": ("taken", "completed", False, False, ""),
        "medicine_not_taken": ("not_taken", "completed", False, False, ""),
        "medicine_later": ("pending", "needs_followup", True, False, ""),
        "medicine_skipped": ("skipped", "completed", False, False, ""),
        "wellbeing_ok": (None, "completed", False, False, ""),
        "feeling_unwell": (None, "completed", True, True, "Parent reported feeling unwell."),
        "help_requested": (None, "completed", True, True, "Parent requested help."),
        "meal_confirmed": (None, "completed", False, False, ""),
        "general_conversation": (None, "completed", False, False, ""),
        "unclear": (None, "completed", True, False, ""),
    }
    medicine_status, checkin_status, followup, alert, reason = rules[intent]
    result["medicine_status"] = medicine_status
    result["checkin_status"] = checkin_status
    result["needs_followup"] = followup
    result["alert_family"] = alert
    given = str(result.get("alert_reason") or "").strip()
    result["alert_reason"] = (given or reason) if alert else ""
    result["reply"] = str(result.get("reply") or safe_fallback_response()["reply"]).strip()
    return result


def _context_note(parent_id):
    """Tell the model who it is talking to and what was just asked (so 'haan le li' means the right thing)."""
    if db is None or parent_id is None:
        return ""
    try:
        p = db.get_parent(parent_id)
        meds = [m for m in db.get_medicines(parent_id) if m["status"] != "Taken"]
        note = f"The parent's name is {p['name']}. "
        if meds:
            note += "Medicines not yet confirmed today: " + ", ".join(f"{m['name']} ({m['time']})" for m in meds) + ". "
        return note
    except Exception:
        return ""


def _history_messages(parent_id, limit=6):
    if db is None or parent_id is None:
        return []
    try:
        return [{"role": r["role"], "content": r["content"]} for r in db.get_chat(parent_id, limit=limit)
                if r["role"] in ("user", "assistant")]
    except Exception:
        return []


def understand_message(parent_text, raise_errors=False, parent_id=None):
    """Understand/classify a parent's message and return a normalized dict.

    Order: 1) emergency words -> deterministic urgent result   2) LLM (with context + recent chat)
           3) safety cross-checks on the LLM answer           4) keyword backup if the LLM fails
    """
    if not isinstance(parent_text, str) or not parent_text.strip():
        return safe_fallback_response()
    parent_text = parent_text.strip()

    if detect_red_flag(parent_text):
        return emergency_result(parent_text)

    try:
        client = _get_client()
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        note = _context_note(parent_id)
        if note:
            messages.append({"role": "system", "content": note})
        messages += _history_messages(parent_id)
        messages.append({"role": "user", "content": parent_text})
        response = client.chat.completions.create(
            model=MODEL_NAME, messages=messages, temperature=0.2, max_tokens=500,
        )
        result = _extract_json(response.choices[0].message.content)
        if not isinstance(result, dict):
            raise ValueError("AI returned JSON that was not an object")
        result = apply_business_rules(result)
        result["source"] = "llm"
    except Exception:
        if raise_errors:
            raise
        return keyword_result(parent_text)

    # --- safety cross-checks: the model may never UNDER-react -------------------------
    if result["intent"] == "medicine_taken" and is_uncertain(parent_text):
        result = apply_business_rules({
            "intent": "unclear", "source": "llm",
            "reply": "Kya aapne dawa pakki tarah le li hai? Bas 'haan' ya 'nahi' bata dein."})
    if fallback_ai is not None and not result["alert_family"]:
        kw = fallback_ai.classify(parent_text)
        if kw in ("help_requested", "feeling_unwell"):  # the LLM missed an obvious call for help
            return keyword_result(parent_text)
    return result


def _save_to_database(result, parent_text, parent_id=None):
    """Save through Member 2's db.py, when present. Database errors are not fatal to reply."""
    if db is None or not hasattr(db, "apply_ai_result"):
        return False
    try:
        checkin_id = None
        med_id = None
        if hasattr(db, "get_latest_unanswered_checkin"):
            try:
                checkin = db.get_latest_unanswered_checkin(parent_id=parent_id)
                if checkin:
                    checkin_id = checkin.get("id")
            except TypeError:
                checkin = db.get_latest_unanswered_checkin()
                if checkin:
                    checkin_id = checkin.get("id")

        medicine_intents = {"medicine_taken", "medicine_not_taken", "medicine_later", "medicine_skipped"}
        if result.get("intent") in medicine_intents and hasattr(db, "find_medicine_for_now"):
            try:
                med = db.find_medicine_for_now(parent_id=parent_id)
                if med:
                    med_id = med.get("id")
            except TypeError:
                med = db.find_medicine_for_now()
                if med:
                    med_id = med.get("id")

        # The team database stores the response status separately from the follow-up flag.
        # Use a supported completed-response status while preserving needs_followup=True.
        db_result = dict(result)
        if db_result.get("checkin_status") == "needs_followup":
            db_result["checkin_status"] = "completed"
        db.apply_ai_result(
            db_result,
            parent_text=parent_text,
            med_id=med_id,
            checkin_id=checkin_id,
            parent_id=parent_id,
        )
        return True
    except Exception as exc:
        # Do not expose technical errors to the elderly parent or stop the reply.
        print("Database save warning:", str(exc))
        return False


def get_ai_reply(parent_text, parent_id=None):
    """Frontend integration: takes parent message, returns only the companion reply string."""
    result = understand_message(parent_text, parent_id=parent_id)
    _save_to_database(result, parent_text, parent_id=parent_id)
    return result["reply"]


if __name__ == "__main__":
    print("Parent Care Companion AI agent module loaded.")
    print("Frontend function: get_ai_reply(parent_text, parent_id=None)")
    print("Test example: print(get_ai_reply('I took my medicine'))")
