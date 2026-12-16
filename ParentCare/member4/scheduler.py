"""
scheduler.py - runs automation.tick() every few seconds in the background (APScheduler).

Two ways to use it:

  1) Inside Streamlit (Member 1, top of app.py - safe to call on every rerun):
         from member4.scheduler import ensure_running
         ensure_running()

  2) As its own process (best for a real deployment):
         python -m member4.run
"""
import logging
import threading

from apscheduler.schedulers.background import BackgroundScheduler

from .automation import tick
from .config import cfg

log = logging.getLogger("member4")

_scheduler = None
_lock = threading.Lock()


def _safe_tick():
    try:
        actions = tick()
        for a in actions:
            log.info("tick: %s", a)
    except Exception:
        log.exception("tick crashed (will try again next time)")


def ensure_running():
    """Start the background scheduler once.  Calling it again does nothing."""
    global _scheduler
    with _lock:
        if _scheduler is not None and _scheduler.running:
            return _scheduler
        sched = BackgroundScheduler(daemon=True)
        sched.add_job(
            _safe_tick, "interval", seconds=cfg.tick_seconds, id="m4_tick",
            max_instances=1, coalesce=True, misfire_grace_time=60,
        )
        sched.start()
        _scheduler = sched
        log.info("Member 4 scheduler started (every %ss)", cfg.tick_seconds)
        _safe_tick()  # catch up immediately, do not wait for the first interval
        return sched


def stop():
    global _scheduler
    with _lock:
        if _scheduler is not None and _scheduler.running:
            _scheduler.shutdown(wait=False)
        _scheduler = None
