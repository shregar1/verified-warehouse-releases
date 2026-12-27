"""What the coordinator serves from: whether it serves, the releases it retains and what pins them."""

from collections import Counter
from collections.abc import Iterable, Iterator
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from threading import RLock
from typing import Any, Final, NamedTuple
from uuid import uuid4

from constants.warehouse import ExitStatus, GateState
from dtos.warehouse.release import ReleaseDTO
from exceptions.app.warehouse.errors import (
    FencedError,
    NoReleaseError,
    ReleaseNotFoundError,
    StartupError,
    WarehouseUnavailableError,
)
from utilities.warehouse.abstraction import IWarehouseUtility


class Retention(NamedTuple):
    """What a prune keeps and what it retires."""

    # The retained releases: the active one and those that readers hold.
    releases: frozenset[str]
    # Their artifacts, and those that unfinished runs have pinned.
    artifacts: frozenset[str]
    # The releases that have just left the index.
    retired: tuple[str, ...]


class ReleaseIndex:
    """The retained releases, and which of them is active. Not locked: the gate locks it."""

    def __init__(self) -> None:
        self._releases: dict[str, ReleaseDTO] = {}
        self._active_id: str | None = None

    @property
    def active(self) -> ReleaseDTO | None:
        return None if self._active_id is None else self._releases[self._active_id]

    def load(self, releases: Iterable[ReleaseDTO], active_id: str | None) -> None:
        """Replace the index. A pointer that names none of the releases refuses the start."""
        retained = {release.id: release for release in releases}
        if active_id is not None and active_id not in retained:
            raise StartupError(ExitStatus.CONFIGURATION, "The active release has no release row")
        self._releases, self._active_id = retained, active_id

    def get(self, release_id: str) -> ReleaseDTO | None:
        return self._releases.get(release_id)

    def activate(self, release: ReleaseDTO) -> ReleaseDTO | None:
        """Retain release and make it the active one. Returns the release it replaced."""
        replaced = self.active
        self._releases[release.id] = release
        self._active_id = release.id
        return replaced

    def shrink(self, pinned: AbstractSet[str]) -> tuple[str, ...]:
        """Forget every release that is neither active nor pinned, and return their ids."""
        retired = tuple(rid for rid in self._releases if rid != self._active_id and rid not in pinned)
        for release_id in retired:
            del self._releases[release_id]
        return retired

    def __iter__(self) -> Iterator[ReleaseDTO]:
        return iter(self._releases.values())


class PinRegistry:
    """What a prune must not drop: releases that readers hold, counted, and artifacts that runs hold.

    Not locked: the gate locks it.
    """

    def __init__(self) -> None:
        self._readers: Counter[str] = Counter()
        self._candidates: dict[str, set[str]] = {}

    def pin_release(self, release_id: str) -> None:
        self._readers[release_id] += 1

    def unpin_release(self, release_id: str) -> None:
        if not self._readers[release_id]:
            raise ValueError(f"No reader pins release {release_id}")
        self._readers[release_id] -= 1
        if not self._readers[release_id]:
            del self._readers[release_id]

    def pin_candidate(self, run_urn: str, artifact_id: str) -> None:
        self._candidates.setdefault(run_urn, set()).add(artifact_id)

    def drop_candidates(self, run_urn: str) -> None:
        self._candidates.pop(run_urn, None)

    def releases(self) -> frozenset[str]:
        return frozenset(self._readers)

    def candidates(self) -> frozenset[str]:
        return frozenset().union(*self._candidates.values())

    def __len__(self) -> int:
        return self._readers.total() + sum(map(len, self._candidates.values()))


class WarehouseGateUtility(IWarehouseUtility):
    """The state of one coordinator process: the gate, its identity, the release index and the pins.

    One lock, the pin lock, guards the index and the pins. Publication, prune and readers that pin a
    release take it, so that a prune never drops what a reader is about to hold. The methods may be
    called from any thread.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # Tells the runs that this process admitted from those that an earlier process left unfinished.
        self.boot_id: Final[str] = uuid4().hex
        # The epoch of the pointer that this process writes under. It stays 0 on a file.
        self.epoch = 0
        self.pin_lock = RLock()
        self._state = GateState.STARTING
        self._index = ReleaseIndex()
        self._pins = PinRegistry()

    @property
    def state(self) -> str:
        """One of GateState."""
        return self._state

    def activate(self) -> None:
        """Start to serve. A gate that is fenced or stopping stays so."""
        with self.pin_lock:
            if self._state == GateState.STARTING:
                self._state = GateState.ACTIVE

    def fence(self) -> None:
        """Another process has taken the warehouse over."""
        with self.pin_lock:
            self._state = GateState.FENCED

    def stop(self) -> None:
        with self.pin_lock:
            self._state = GateState.STOPPING

    def require_active(self) -> None:
        """Refuse to serve unless the gate is ACTIVE."""
        state = self._state
        if state == GateState.FENCED:
            raise FencedError()
        if state != GateState.ACTIVE:
            raise WarehouseUnavailableError(f"The gate is {state}")

    def load(self, releases: Iterable[ReleaseDTO], active_id: str | None) -> None:
        """Take the retained releases and the pointer as the catalog holds them at start."""
        with self.pin_lock:
            self._index.load(releases, active_id)

    def active_release(self) -> ReleaseDTO | None:
        with self.pin_lock:
            return self._index.active

    @contextmanager
    def pinned(self, release_id: str | None = None) -> Iterator[ReleaseDTO]:
        """The named release, or the active one, which no prune drops while the block runs.

        Raises NoReleaseError before the first release and ReleaseNotFoundError for one that is not
        retained. The block may await. The pin is dropped however the block ends.
        """
        with self.pin_lock:
            release = self._index.active
            if release is None:
                raise NoReleaseError()
            if release_id is not None:
                release = self._index.get(release_id)
                if release is None:
                    raise ReleaseNotFoundError(release_id)
            self._pins.pin_release(release.id)
        try:
            yield release
        finally:
            with self.pin_lock:
                self._pins.unpin_release(release.id)

    def pin_candidate(self, run_urn: str, artifact_id: str) -> None:
        """Keep an artifact of an unfinished run. Pin it before its table exists."""
        with self.pin_lock:
            self._pins.pin_candidate(run_urn, artifact_id)

    def drop_candidates(self, run_urn: str) -> None:
        """Drop the artifact pins of a run that has ended."""
        with self.pin_lock:
            self._pins.drop_candidates(run_urn)

    def publish(self, release: ReleaseDTO, run_urn: str) -> ReleaseDTO | None:
        """Make a committed release the active one and drop the candidate pins of its run.

        Call it only after the commit. Returns the release it replaced, None for the first one.
        """
        with self.pin_lock:
            replaced = self._index.activate(release)
            self._pins.drop_candidates(run_urn)
            return replaced

    def retain(self) -> Retention:
        """Retire every release that is neither active nor pinned, and say what a prune must keep.

        A prune lists the artifact tables first and calls this after, so that a table it listed and
        that a run still wants is already pinned.
        """
        with self.pin_lock:
            retired = self._index.shrink(self._pins.releases())
            releases = tuple(self._index)
            artifacts = self._pins.candidates().union(*(release.artifacts.values() for release in releases))
            return Retention(frozenset(release.id for release in releases), artifacts, retired)

    @property
    def pin_count(self) -> int:
        """The reader pins and the pinned candidate artifacts."""
        with self.pin_lock:
            return len(self._pins)
