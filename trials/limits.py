"""A daily question cap, so a public demo cannot run up the model's bill. Counts live in memory: one server process,
and no visitor address is ever written down. A restart starts the day again."""
from __future__ import annotations

import ipaddress
import os
import threading
from datetime import date, datetime, timezone


def visitor(address: str | None) -> str:
    """One IPv6 home holds a whole /64, so it counts as one visitor. Anything unreadable shares one count."""
    try:
        ip = ipaddress.ip_address((address or "").strip())
    except ValueError:
        return "unknown"
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


class DailyCap:
    """0 switches a limit off."""

    def __init__(self, per_visitor: int = 0, total: int = 0, today=lambda: datetime.now(timezone.utc).date()):
        self.per_visitor, self.total, self._today = per_visitor, total, today
        self._day: date | None = None
        self._counts: dict[str, int] = {}
        self._all = 0
        self._lock = threading.Lock()

    def take(self, who: str) -> str | None:
        """Counts one question. Returns the reason when it is refused; a refused question is not counted."""
        with self._lock:
            if (day := self._today()) != self._day:
                self._day, self._counts, self._all = day, {}, 0
            if self.per_visitor and self._counts.get(who, 0) >= self.per_visitor:
                return f"That is {self.per_visitor} questions today, the limit of this demo. It starts again at midnight UTC."
            if self.total and self._all >= self.total:
                return "This demo has answered all it may today. It starts again at midnight UTC."
            self._counts[who] = self._counts.get(who, 0) + 1
            self._all += 1
            return None


def cap_from_env() -> DailyCap:
    return DailyCap(int(os.environ.get("ASK_DAILY_PER_VISITOR", "0")), int(os.environ.get("ASK_DAILY_TOTAL", "0")))
