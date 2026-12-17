"""Call counter and limits for the Gemini API.

* per-minute limit: wait automatically until a slot frees up
* per-day limit: stop and report when the day's quota is used; Google resets it
  at midnight Pacific time (15:00 Vietnam time in winter, 14:00 in summer)
* every attempt, retries included, is counted
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from typing import Callable, Optional

try:
    from zoneinfo import ZoneInfo
    PT = ZoneInfo("America/Los_Angeles")
except Exception:  # pragma: no cover
    PT = None


class DailyLimitReached(Exception):
    def __init__(self, reset_at: datetime):
        super().__init__("daily limit reached")
        self.reset_at = reset_at


def pacific_day(now: Optional[float] = None) -> str:
    t = datetime.fromtimestamp(now if now is not None else time.time(), tz=PT) if PT else datetime.utcfromtimestamp((now or time.time()) - 8 * 3600)
    return t.strftime("%Y-%m-%d")


def next_reset(now: Optional[float] = None) -> datetime:
    """Next midnight Pacific time, as an aware datetime."""
    if PT is None:
        base = datetime.utcfromtimestamp((now or time.time()) - 8 * 3600)
        return (base + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=8)
    t = datetime.fromtimestamp(now if now is not None else time.time(), tz=PT)
    nxt = (t + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    # re-localise so DST changes are handled
    return nxt.replace(tzinfo=None).replace(tzinfo=PT)


class RateLimiter:
    def __init__(self, store_path: str, rpm: int = 10, rpd: int = 250, warn_at: float = 0.8,
                 on_event: Optional[Callable[[str, dict], None]] = None, clock=time.time, sleep=time.sleep):
        self.path = store_path
        self.rpm, self.rpd, self.warn_at = rpm, rpd, warn_at
        self.on_event = on_event or (lambda k, d: None)
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.minute: deque[float] = deque()
        self.day = pacific_day(self.clock())
        self.day_count = 0
        self._warned = False
        self._load()

    # ---- persistence ----
    def _load(self) -> None:
        try:
            d = json.load(open(self.path, encoding="utf-8"))
            if d.get("day") == pacific_day(self.clock()):
                self.day = d["day"]
                self.day_count = int(d.get("count", 0))
            self.minute = deque(t for t in d.get("minute", []) if self.clock() - t < 60)
        except Exception:
            pass

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            json.dump({"day": self.day, "count": self.day_count, "minute": list(self.minute)}, open(tmp, "w"))
            os.replace(tmp, self.path)
        except Exception:
            pass

    # ---- state ----
    def _roll(self) -> None:
        now = self.clock()
        d = pacific_day(now)
        if d != self.day:
            self.day, self.day_count, self._warned = d, 0, False
        while self.minute and now - self.minute[0] >= 60:
            self.minute.popleft()

    def status(self) -> dict:
        with self.lock:
            self._roll()
            return {"minute": len(self.minute), "rpm": self.rpm, "day": self.day_count, "rpd": self.rpd,
                    "reset_at": next_reset(self.clock()).isoformat()}

    def acquire(self, cancelled: Optional[Callable[[], bool]] = None) -> None:
        """Block until a call may be made; raise DailyLimitReached when the day is used up."""
        while True:
            with self.lock:
                self._roll()
                if self.rpd and self.day_count >= self.rpd:
                    raise DailyLimitReached(next_reset(self.clock()))
                if not self.rpm or len(self.minute) < self.rpm:
                    now = self.clock()
                    self.minute.append(now)
                    self.day_count += 1
                    self._save()
                    st = {"minute": len(self.minute), "rpm": self.rpm, "day": self.day_count, "rpd": self.rpd}
                    warn = (self.rpd and self.day_count >= self.warn_at * self.rpd and not self._warned)
                    if warn:
                        self._warned = True
                    break
                wait = 60 - (self.clock() - self.minute[0]) + 0.2
            self.on_event("wait_minute", {"seconds": round(wait, 1)})
            end = self.clock() + wait
            while self.clock() < end:
                if cancelled and cancelled():
                    raise InterruptedError
                self.sleep(min(0.5, max(end - self.clock(), 0)))
        self.on_event("count", st)
        if warn:
            self.on_event("warn_day", st)

    def mark_exhausted(self) -> None:
        """Google said the day's quota is gone: trust it."""
        with self.lock:
            self._roll()
            self.day_count = max(self.day_count, self.rpd or self.day_count)
            self._save()
