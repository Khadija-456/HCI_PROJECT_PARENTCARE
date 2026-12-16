"""
config.py - every number you may want to change lives here.

Change a value without touching code by setting an environment variable
(or a line in your .env file):  M4_<NAME IN CAPITALS>=value
Example:  M4_CHECKIN_ALERT_MIN=5     (alert the family after 5 minutes - handy for a live demo)
"""
import os
from dataclasses import dataclass, fields

try:  # .env support is optional
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


@dataclass
class Config:
    # ---- missed check-in rules (minutes AFTER the check-in message was sent) ----
    checkin_followup_min: float = 30   # no answer -> gentle follow-up message
    checkin_alert_min: float = 60      # still no answer -> alert the family

    # ---- medicine rules (minutes AFTER the reminder was sent) ----
    med_followup_min: float = 20       # still Pending -> gentle follow-up
    med_alert_min: float = 45          # still Pending -> mark 'Not confirmed' + alert the family

    # ---- when the AI said "I'll take it later" ----
    later_followup_min: float = 30     # ask again this many minutes after the parent's reply

    # ---- scheduling behaviour ----
    grace_min: float = 15              # if the app was off at 9:00, still send until 9:15, never later
    stagger_min: float = 2             # check-in at the same minute as a medicine reminder waits this long
    multi_miss_threshold: int = 3      # this many missed check-ins in one day -> one stronger alert
    tick_seconds: int = 30             # how often the scheduler looks at the clock

    # ---- where FAMILY alerts show up ----
    # True  = only inside the app (dashboard notifications). Nothing goes to anyone's WhatsApp/Telegram/SMS.
    # False = ALSO push each alert to the family's linked WhatsApp / Telegram.
    family_alerts_app_only: bool = True

    # ---- voice ----
    voice_replies: bool = False        # also send the reply as a voice note (WhatsApp)
    stt_model: str = "whisper-large-v3"
    voice_dir: str = "voice_out"

    @classmethod
    def from_env(cls):
        cfg = cls()
        for f in fields(cls):
            raw = os.environ.get("M4_" + f.name.upper())
            if raw is None or raw == "":
                continue
            try:
                if f.type is bool:
                    value = raw.strip().lower() in ("1", "true", "yes", "on")
                else:
                    value = f.type(raw)
                setattr(cfg, f.name, value)
            except (TypeError, ValueError):
                pass  # ignore a badly typed value, keep the default
        return cfg

    def demo_speed(self):
        """Squeeze everything into seconds so a live demo does not need a 2-hour wait."""
        self.checkin_followup_min = 0.15
        self.checkin_alert_min = 0.35
        self.med_followup_min = 0.15
        self.med_alert_min = 0.3
        self.later_followup_min = 0.15
        self.stagger_min = 0
        self.tick_seconds = 5
        return self


cfg = Config.from_env()
