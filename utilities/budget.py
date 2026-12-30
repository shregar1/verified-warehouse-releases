import math
from collections import deque
from threading import Lock

from fastapi import HTTPException


class Budget:
    """Bounded rolling minute, shared across connections and independent of client IP."""

    def __init__(self, limit, clock):
        self.limit = limit
        self.clock = clock
        self.times = deque()
        self.lock = Lock()

    def take(self):
        with self.lock:
            now = self.clock()
            while self.times and self.times[0] <= now - 60:
                self.times.popleft()
            if len(self.times) >= self.limit:
                delay = max(1, math.ceil(60 - (now - self.times[0])))
                raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(delay)})
            self.times.append(now)
