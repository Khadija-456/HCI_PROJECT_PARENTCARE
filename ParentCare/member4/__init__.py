"""
member4  -  AUTOMATION, VOICE AND NOTIFICATIONS  (Member 4)

Make the companion talk first (reminders + check-ins), notice silence
(follow-ups + family alerts), and understand voice messages.

Everything here talks to the database ONLY through Member 2's db.py.

Most useful entry points:
    from member4.scheduler import ensure_running   # start the automation (Member 1: call once in app.py)
    from member4.automation import tick            # run one "look at the clock" step (used by tests/demo)
    from member4.voice import transcribe, speak, process_voice_message
    from member4.inbound import handle_inbound     # one entry point for WhatsApp / voice / text
"""
