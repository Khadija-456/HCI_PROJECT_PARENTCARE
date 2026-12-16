"""
fallback_ai.py - a SMALL keyword "brain" used ONLY as a stand-in.

Why it exists:
  * I can test and demo my reminders/voice/WhatsApp flow today, before Member 3's real AI is ready.
  * It is the backup plan if the AI API is down during the presentation.

It is NOT the real AI.  Member 3's get_ai_reply replaces it (see inbound.load_ai_fn).
It returns exactly the JSON shape agreed with Member 2 and saves it through db.apply_ai_result.
Safety rules are the same: no diagnosis, no dosage, nothing is "taken" unless clearly said.
"""
import re

import db

_REPLIES = {
    "medicine_taken": "MashAllah, bohat acha. Apna khayal rakhein.",
    "medicine_not_taken": "Theek hai, jab le len to mujhe bata dijiye ga.",
    "medicine_later": "Theek hai, main thori dair baad dobara pooch lunga.",
    "medicine_skipped": "Theek hai, main ghar walon ko bata deta hoon ke aaj dawa nahi li.",
    "wellbeing_ok": "Alhamdulillah, ye sun kar acha laga.",
    "feeling_unwell": "Afsos hua sun kar. Kya aap chahte hain main ghar walon ko inform karoon?",
    "help_requested": "Main abhi ghar walon ko inform kar raha hoon. Aap fikar na karein.",
    "meal_confirmed": "Bohat acha, shukriya bata'ne ka.",
    "general_conversation": "Ji, acha laga aap se baat kar ke.",
    "unclear": "Maaf kijiye, main theek se samajh nahi saka. Kya aap dobara bata sakte hain?",
}


def _has(t, *words):
    return any(w in t for w in words)


def classify(text):
    t = re.sub(r"[^\w\s؀-ۿ]", " ", str(text).lower())
    t = " ".join(t.split())
    if _has(t, "madad", "help", "bachao", "مدد"):
        return "help_requested"
    if _has(t, "tabiyat theek nahi", "tabiyat kharab", "tabiyat acchi nahi", "tabiat theek nahi",
            "bimar", "dard", "chakkar", "طبیعت ٹھیک نہیں", "طبیعت خراب"):
        return "feeling_unwell"
    if _has(t, "shayad", "pata nahi", "yaad nahi"):
        return "unclear"
    if _has(t, "nahi leni", "nahi lunga", "nahi lungi", "skip", "mat do"):
        return "medicine_skipped"
    if _has(t, "baad", "thori dair", "thodi der") and _has(t, "lun", "khaun", "khaoon", "kha lun", "le lu"):
        return "medicine_later"
    if _has(t, "nahi li", "nahi khayi", "nahi khai", "abhi nahi", "nahi kha"):
        return "medicine_not_taken"
    if _has(t, "dawa le li", "dawa kha li", "dawai le li", "le li", "kha li hai", "dawa li hai", "لے لی"):
        return "medicine_taken"
    if _has(t, "nashta", "lunch", "khana kha", "khana khaya", "naashta"):
        return "meal_confirmed"
    if _has(t, "theek hoon", "theek hun", "theek hu", "khairiyat", "alhamdulillah", "bilkul theek", "ٹھیک ہوں"):
        return "wellbeing_ok"
    if len(t.split()) <= 2:
        return "unclear"
    return "general_conversation"


def analyse(text):
    intent = classify(text)
    return {
        "intent": intent,
        "confidence": 0.6,
        "medicine_status": {"medicine_taken": "taken", "medicine_not_taken": "not_taken",
                            "medicine_later": "later", "medicine_skipped": "skipped"}.get(intent),
        "checkin_status": "needs_followup" if intent == "medicine_later" else (
            "completed" if intent in ("medicine_taken", "wellbeing_ok", "meal_confirmed", "feeling_unwell",
                                       "help_requested", "general_conversation") else None),
        "needs_followup": intent in ("medicine_later", "feeling_unwell"),
        "alert_family": intent in ("feeling_unwell", "help_requested", "medicine_skipped"),
        "alert_reason": {"feeling_unwell": "Parent reported feeling unwell",
                         "help_requested": "Parent asked for help",
                         "medicine_skipped": "Parent said they are skipping a medicine"}.get(intent),
        "reply": _REPLIES[intent],
    }


def get_ai_reply(parent_text, parent_id=None):
    """Same contract as Member 3's function: text in, reply text out - and the records are saved."""
    result = analyse(parent_text)
    med = db.find_medicine_for_now(parent_id)
    ci = db.get_latest_unanswered_checkin(parent_id)
    db.apply_ai_result(
        result, parent_text=parent_text,
        med_id=med["id"] if med else None,
        checkin_id=ci["id"] if ci else None,
        parent_id=parent_id,
    )
    return result["reply"]
