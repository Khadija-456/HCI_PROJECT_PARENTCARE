"""
check_telegram.py - tells you in plain words if your Telegram setup works.

    python check_telegram.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import db  # noqa: E402
from member4 import state, telegram_bot as tg  # noqa: E402  (this also loads your .env)


def say(ok, text):
    print(("  OK    " if ok else "  FAIL  ") + text)
    return ok


def main():
    print("\nTelegram check\n")
    if not say(tg.configured(), "Step 1: .env has TELEGRAM_BOT_TOKEN"):
        print("        -> Telegram -> @BotFather -> /newbot -> copy the token -> paste it in .env "
              "as TELEGRAM_BOT_TOKEN=...")
        return
    me = tg.get_me()
    if not say(bool(me), "Step 2: Telegram accepts the token"):
        print("        -> Check the token has no spaces or quotes, and that you have internet.")
        return
    print(f"        Your bot: https://t.me/{me.get('username')}")

    pid = db.get_parent()["id"]
    if pid is None:
        say(False, "Step 3: no family registered yet (run: python db.py --seed)")
        return
    say(True, f"Step 3: parent found: {db.get_parent(pid)['name']}")
    code = db.get_link_code(pid)
    if code:
        print(f"        Parent link code: {code}   (send it to the bot from the PARENT's Telegram)")
    else:
        print("        The link code is used or expired. New one:  python -c \"import db;print(db.regenerate_link_code())\"")
    pc, fc = tg.parent_chat(pid), tg.family_chat(pid)
    say(bool(pc), "Step 4: parent's Telegram is linked" + ("" if pc else "  (send the 6-digit code to your bot)"))
    say(bool(fc), "Step 5: family's Telegram is linked" + ("" if fc else "  (send the bot: /family <phone> <password>)"))
    if pc:
        ok = tg.send_text(pc, "Test: Parent Care Companion Telegram link works.")
        say(ok, "Step 6: test message sent to the parent's Telegram")
    print("\n  Then run:  python -m member4.telegram_run\n")


if __name__ == "__main__":
    main()
