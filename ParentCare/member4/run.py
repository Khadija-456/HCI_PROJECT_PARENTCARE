"""
python -m member4.run          run the automation as its own process (Ctrl+C to stop)
python -m member4.run --once   do one tick and exit (good for a quick check)
"""
import logging
import sys
import time

from .config import cfg
from .scheduler import ensure_running, stop
from .automation import tick


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if "--once" in sys.argv:
        for a in tick() or ["nothing due right now"]:
            print(a)
        return
    ensure_running()
    print(f"Member 4 automation running (checks every {cfg.tick_seconds}s). Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop()


if __name__ == "__main__":
    main()
