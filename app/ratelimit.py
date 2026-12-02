"""
app/ratelimit.py
----------------
Per-user limit on AI evaluations for students (STUDENT_EVALUATIONS_PER_HOUR),
so a student account cannot run up LLM costs. Teachers and admins are not
limited. In-memory sliding window: per process, reset on restart.
"""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException

_lock = threading.Lock()
_events: dict = {}
_WINDOW = 3600.0


def check_evaluation_quota(principal) -> None:
    """Raise 429 when a student has used up this hour's evaluations."""
    from config import get_settings

    if principal.anonymous or principal.at_least("teacher"):
        return
    limit = get_settings().student_evaluations_per_hour
    now = time.monotonic()
    with _lock:
        events = _events.setdefault(principal.id, deque())
        while events and now - events[0] > _WINDOW:
            events.popleft()
        if len(events) >= limit:
            wait = int(_WINDOW - (now - events[0])) + 1
            raise HTTPException(
                status_code=429,
                detail=f"You have used all {limit} evaluations for this hour. Try again in {wait // 60 + 1} minutes.",
                headers={"Retry-After": str(wait)},
            )
        events.append(now)


def reset() -> None:
    with _lock:
        _events.clear()
