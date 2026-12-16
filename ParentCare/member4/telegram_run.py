"""
python -m member4.telegram_run                 Telegram bot + reminders/check-ins/alerts, all in one process
python -m member4.telegram_run --no-scheduler  only listen to Telegram (the Streamlit app runs the scheduler)

Leave this window open while you demo.  Ctrl+C stops it.
"""
import logging
import sys
import time

import db

from . import inbound, telegram_bot as tg
from .config import cfg


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("member4.telegram")
    if not tg.configured():
        print("\nNo TELEGRAM_BOT_TOKEN found.\n"
              "  1. In Telegram open @BotFather, send /newbot, copy the token.\n"
              "  2. Put it in your .env file:  TELEGRAM_BOT_TOKEN=123456:ABC...\n"
              "  3. Run this again.\n")
        return
    me = tg.get_me()
    if not me:
        print("\nTelegram did not accept the token (or there is no internet). Run: python check_telegram.py\n")
        return
    tg.delete_webhook()
    print(f"\nBot is online:  https://t.me/{me.get('username')}   (open it in Telegram and press Start)")
    code = db.get_link_code()
    print(f"Parent link code: {code}" if code else
          "No valid link code (it was used or expired). Make a new one with: python -c \"import db;print(db.regenerate_link_code())\"")
    print("Family: send the bot  /family <phone> <password>     (demo family: /family 03001234567 demo123)\n")

    if "--no-scheduler" not in sys.argv:
        from .scheduler import ensure_running
        ensure_running()
        print(f"Reminders and check-ins are running too (every {cfg.tick_seconds}s).")
    print("Listening... Ctrl+C to stop.\n")

    ai_fn = inbound.load_ai_fn()
    offset = None
    try:
        while True:
            updates = tg.get_updates(offset)
            if updates is None:       # network problem: wait a little, then try again
                time.sleep(3)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                try:
                    tg.handle_update(u, ai_fn=ai_fn)
                except Exception:
                    log.exception("could not handle a Telegram message")
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
