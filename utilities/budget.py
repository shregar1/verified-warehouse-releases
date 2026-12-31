"""Define budget utilities types.

Import Budget, PrincipalBudget from utilities.budget.

Class:
    Budget: Bounded rolling minute, shared across connections and independent of client IP.
    PrincipalBudget: Charge peer, user and global quotas together. Storage is bounded by the global limit.

Method:
    None.

Var:
    None.

Example:
    >>> from utilities.budget import Budget
    >>> callable(Budget.take)
    True
"""

import math
from collections import deque
from threading import Lock

from dependencies.exception import ExceptionDependency
from exceptions import app
from utilities.abstraction import IUtility


class Budget(IUtility):
    """Bounded rolling minute, shared across connections and independent of client IP.

    Attributes:
        limit (int): Upper bound enforced by the operation.
        clock (Callable): Time source used to evaluate expiry or elapsed time.
        times (Any): Times.
        lock (Lock): Lock.

    Methods:
        take() (None): Take budget.

    Example:
        >>> from utilities.budget import Budget
        >>> callable(Budget.take)
        True
    """

    def __init__(self, limit, clock):
        """Initialize Budget with limit, clock.

        Args:
            limit (int): Upper bound enforced by the operation.
            clock (Callable): Time source used to evaluate expiry or elapsed time.

        Returns:
            None.

        Raises:
            None.
        """
        self.limit = limit
        self.clock = clock
        self.times = deque()
        self.lock = Lock()

    def take(self):
        """Take budget.

        Args:
            None.

        Returns:
            None.

        Raises:
            app.RateLimited: When len(self.times) >= self.limit evaluates to true.
        """
        with self.lock:
            now = self.clock()
            while self.times and self.times[0] <= now - 60:
                self.times.popleft()
            if len(self.times) >= self.limit:
                delay = max(1, math.ceil(60 - (now - self.times[0])))
                raise ExceptionDependency.create(app.RateLimited, retry_after=delay)
            self.times.append(now)


class PrincipalBudget(IUtility):
    """Charge peer, user and global quotas together. Storage is bounded by the global limit.

    Attributes:
        clock (Callable): Time source used to evaluate expiry or elapsed time.
        limit (int): Upper bound enforced by the operation.
        named_limit (int): Named limit.
        events (Any): Events.
        lock (Lock): Lock.

    Methods:
        take(peer, username) (None): Take principal budget.

    Example:
        >>> from utilities.budget import PrincipalBudget
        >>> from inspect import signature
        >>> 'peer' in signature(PrincipalBudget.take).parameters
        True
    """

    def __init__(self, clock, limit=300, named_limit=100):
        """Initialize PrincipalBudget with clock, limit, named_limit.

        Args:
            clock (Callable): Time source used to evaluate expiry or elapsed time.
            limit (int): Upper bound enforced by the operation.
            named_limit (int): Named limit.

        Returns:
            None.

        Raises:
            None.
        """
        self.clock = clock
        self.limit = limit
        self.named_limit = named_limit
        self.events = deque()
        self.lock = Lock()

    def take(self, peer, username):
        """Take principal budget.

        Args:
            peer (Any): Peer.
            username (str): Account name used for lookup.

        Returns:
            None.

        Raises:
            app.RateLimited: When deadlines evaluates to true.
        """
        with self.lock:
            now = self.clock()
            while self.events and self.events[0][0] <= now - 60:
                self.events.popleft()
            deadlines = []
            if len(self.events) >= self.limit:
                deadlines.append(self.events[0][0] + 60)
            # Anonymous service principals share only the global rolling quota.
            # Avoid rescanning and allocating two lists for every service read.
            if username:
                peers = [t for t, ip, account in self.events if ip == peer and account]
                users = [t for t, _, account in self.events if account == username]
                if len(peers) >= self.named_limit:
                    deadlines.append(peers[0] + 60)
                if len(users) >= self.named_limit:
                    deadlines.append(users[0] + 60)
            if deadlines:
                delay = max(1, math.ceil(max(deadlines) - now))
                raise ExceptionDependency.create(app.RateLimited, retry_after=delay)
            self.events.append((now, peer, username))
