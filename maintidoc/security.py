"""Contrôles locaux du service mono-processus."""
from collections import OrderedDict, deque
from math import ceil
from threading import Lock
from time import monotonic


class RateLimit:
    """Fenêtre glissante bornée. Les clés ne contiennent jamais de jetons."""

    def __init__(self, maximum, seconds=60, capacity=4096):
        self.maximum = maximum
        self.seconds = seconds
        self.capacity = capacity
        self.events = OrderedDict()
        self.lock = Lock()

    def retry_after(self, key, *, record=True):
        with self.lock:
            now = monotonic()
            if not record and key not in self.events:
                return 0
            if key not in self.events and len(self.events) >= self.capacity:
                self.events.popitem(last=False)
            queue = self.events.setdefault(key, deque())
            self.events.move_to_end(key)
            while queue and queue[0] <= now - self.seconds:
                queue.popleft()
            if len(queue) >= self.maximum:
                return max(1, ceil(queue[0] + self.seconds - now))
            if record:
                queue.append(now)
            return 0
