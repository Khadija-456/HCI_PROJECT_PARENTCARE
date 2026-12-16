"""
templates.py - every message the companion sends on its own.

Parent messages: warm Roman Urdu, gender-neutral wording, short, one question.
Family messages: plain English (like the examples in the project document).

Safety: none of these messages diagnose, advise a dose, or call an unanswered
message an emergency.
"""
from .state import parse_clock


def period_of(clock_text):
    """'2:00 PM' -> 'afternoon'"""
    t = parse_clock(clock_text)
    if t is None:
        return "day"
    if t.hour < 12:
        return "morning"
    if t.hour < 17:
        return "afternoon"
    if t.hour < 21:
        return "evening"
    return "night"


# ------------------------------ to the parent ------------------------------
def med_reminder(name, med, time, notes=""):
    text = f"Assalamualaikum {name}! Aapki {time} wali dawa ({med}) ka waqt ho gaya hai. Kya aapne dawa le li?"
    if notes:
        text += f" Hidayat: {notes}."
    return text


def med_followup(name, med, time):
    return (f"{name}, aapki {time} wali dawa ({med}) ke baare mein abhi tak pata nahi chala. "
            f"Jab le len to bas 'haan, le li' bata dein.")


def med_retry(name, med, time):
    return f"{name}, kya aapne ab dawa ({med}, {time} wali) le li?"


def wellbeing_followup(name):
    return f"{name}, ab aapki tabiyat kaisi hai? Kisi cheez ki zaroorat ho to bata dein."


def checkin(name, period):
    if period == "morning":
        return f"Assalamualaikum {name}! Aapki subah kaisi guzar rahi hai?"
    if period == "afternoon":
        return f"{name}, kya aapne lunch kar liya? Aap kaisi hain?"
    if period == "evening":
        return f"{name}, sab khairiyat hai? Aaj ka din kaisa raha?"
    return f"{name}, raat ho gayi hai. Sab theek hai na?"


def checkin_followup(name):
    return f"{name}, aap theek hain? Jab waqt mile to bas ek chhota sa jawab de dein."


NO_VOICE = "Aapki awaaz saaf sunai nahi di. Kya aap likh kar bata sakte hain?"


# ------------------------------ to the family ------------------------------
def alert_missed_checkin(parent, label):
    period = period_of(label)
    return (f"Attention: {parent} has not responded to the {period} check-in ({label}). "
            f"Please contact them to make sure everything is okay.")


def alert_medicine_unconfirmed(parent, med, time):
    return (f"{parent} has not confirmed taking {med} (due {time}) after a reminder and a follow-up. "
            f"Please check with them. (Not confirmed does not mean it was missed.)")


def alert_many_missed(parent, n):
    return (f"{parent} has not replied to {n} check-ins today. It may be nothing (resting, phone away), "
            f"but it would be good to give them a call.")


def info_recovered(parent, label):
    return f"Good news: {parent} replied to the {label} check-in."
