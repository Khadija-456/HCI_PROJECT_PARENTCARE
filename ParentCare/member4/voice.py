"""
voice.py - speech-to-text (parent's voice note -> text) and text-to-speech.

Speech-to-text : Whisper large-v3 through Groq (same GROQ_API_KEY Member 3 uses; fast and free tier).
Text-to-speech : gTTS (Google voice, needs internet, no key).

Everything fails SOFT: if there is no key / no internet / bad audio, functions return
None and the caller falls back to text (the backup plan in the project document).

Two things to know:
  * Whisper writes Urdu in URDU SCRIPT (e.g. "ہاں بیٹا، دوا لے لی"), not Roman Urdu.
    Member 3's AI prompt must handle Urdu script too (a modern LLM does; just test it).
  * gTTS has a real Urdu voice, but it can only read Urdu SCRIPT well.  Roman Urdu is
    read with an English/Indian-accent voice, which is understandable but not perfect.
    For the cleanest demo, let the AI return the reply in Urdu script when a voice reply is wanted.
"""
import hashlib
import logging
import os
import re

from .config import cfg
from . import templates as T

log = logging.getLogger("member4.voice")

_URDU_SCRIPT = re.compile(r"[؀-ۿ]")
# A tiny vocabulary hint helps Whisper spell everyday words correctly
_STT_PROMPT = "دوا لے لی، ناشتہ، طبیعت ٹھیک نہیں، مجھے مدد چاہیے، بیٹا"


def _client():
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    from groq import Groq

    return Groq(api_key=key)


def transcribe(audio, language="ur", filename=None):
    """audio = file path OR raw bytes (e.g. WhatsApp .ogg).  Returns text or None."""
    try:
        client = _client()
        if client is None:
            log.warning("No GROQ_API_KEY - voice transcription skipped")
            return None
        if isinstance(audio, (bytes, bytearray)):
            data, name = bytes(audio), filename or "voice.ogg"
        else:
            with open(audio, "rb") as f:
                data = f.read()
            name = filename or os.path.basename(str(audio))
        result = client.audio.transcriptions.create(
            file=(name, data),
            model=cfg.stt_model,
            language=language,
            prompt=_STT_PROMPT,
            temperature=0,
        )
        text = (getattr(result, "text", None) or str(result or "")).strip()
        return text or None
    except Exception as e:
        log.warning("Transcription failed: %s", e)
        return None


def speak(text, out_dir=None):
    """Text -> mp3 file path (None if it cannot be made)."""
    try:
        from gtts import gTTS

        text = (text or "").strip()
        if not text:
            return None
        out_dir = out_dir or cfg.voice_dir
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, hashlib.sha1(text.encode("utf-8")).hexdigest()[:16] + ".mp3")
        if os.path.exists(path):
            return path
        if _URDU_SCRIPT.search(text):
            gTTS(text=text, lang="ur").save(path)
        else:  # Roman Urdu: the Indian-English voice is the closest sound
            gTTS(text=text, lang="en", tld="co.in").save(path)
        return path
    except Exception as e:
        log.warning("Text-to-speech failed: %s", e)
        return None


def process_voice_message(audio, ai_reply_fn, want_audio=False, filename=None):
    """voice -> text -> AI -> reply (-> voice).  Never raises.

    ai_reply_fn: Member 3's get_ai_reply(text) -> reply string.
    Returns {"ok", "transcript", "reply", "audio_path"}.
    'transcript' is returned so the screen can show it and let a human correct it
    (backup plan: 'Urdu speech recognition is inaccurate -> manual correction').
    """
    text = transcribe(audio, filename=filename)
    if not text or len(text.strip()) < 2:
        return {"ok": False, "transcript": text, "reply": T.NO_VOICE, "audio_path": None}
    try:
        reply = ai_reply_fn(text)
    except Exception:
        log.exception("AI failed on voice transcript")
        return {"ok": False, "transcript": text, "reply": T.NO_VOICE, "audio_path": None}
    return {"ok": True, "transcript": text, "reply": reply,
            "audio_path": speak(reply) if want_audio else None}
