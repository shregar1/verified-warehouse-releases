import math
from collections import deque
from threading import Lock

from dependencies.exception import ExceptionDependency
from exceptions import app
from utilities.abstraction import IUtility


class Budget(IUtility):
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
                raise ExceptionDependency.create(app.RateLimited, retry_after=delay)
            self.times.append(now)


class PrincipalBudget(IUtility):
    """Charge peer, user and global quotas together. Storage is bounded by the global limit."""

    def __init__(self, clock, limit=300, named_limit=100):
        self.clock = clock
        self.limit = limit
        self.named_limit = named_limit
        self.events = deque()
        self.lock = Lock()

    def take(self, peer, username):
        with self.lock:
            now = self.clock()
            while self.events and self.events[0][0] <= now - 60:
                self.events.popleft()
            peers = [t for t, ip, account in self.events if ip == peer and account]
            users = [t for t, _, account in self.events if username and account == username]
            deadlines = []
            if len(self.events) >= self.limit:
                deadlines.append(self.events[0][0] + 60)
            if username and len(peers) >= self.named_limit:
                deadlines.append(peers[0] + 60)
            if len(users) >= self.named_limit:
                deadlines.append(users[0] + 60)
            if deadlines:
                delay = max(1, math.ceil(max(deadlines) - now))
                raise ExceptionDependency.create(app.RateLimited, retry_after=delay)
            self.events.append((now, peer, username))
