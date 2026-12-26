"""Single-process sliding windows for the single-worker demo."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class WriteBudget:
    def __init__(self, per_peer=60, total=240, live=3, seconds=60):
        self.per_peer = per_peer
        self.total = total
        self.live = live
        self.seconds = seconds
        self.writes = deque()
        self.lock = Lock()

    def retry_after(self, peer: str, *, live=False) -> int:
        with self.lock:
            now = monotonic()
            while self.writes and self.writes[0][0] <= now - self.seconds:
                self.writes.popleft()
            # One bounded queue even when clients rotate cookies or addresses.
            same = [t for t, ip, _ in self.writes if ip == peer]
            provider = [t for t, _, used in self.writes if used]
            waits = []
            if len(self.writes) >= self.total:
                waits.append(self.writes[0][0])
            if len(same) >= self.per_peer:
                waits.append(same[0])
            if live and len(provider) >= self.live:
                waits.append(provider[0])
            if waits:
                return max(1, ceil(max(waits) + self.seconds - now))
            self.writes.append((now, peer, live))
            return 0
