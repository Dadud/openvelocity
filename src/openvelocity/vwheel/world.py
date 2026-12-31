"""One deterministic clock for every simulated chip, wire and model. No device access.

Time is a whole number of picoseconds. The chip that is furthest behind always runs next, up to
the next event or `quantum` past the others. So two chips see each other at most `quantum` late;
a smaller one is slower and more exact, and tests check that results don't depend on it.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
import heapq
import random

US = 1_000_000
MS = 1000 * US


class Unmodelled(RuntimeError):
    """The program used hardware nobody has modelled, so any answer would be made up."""


class World:
    def __init__(self, seed: int = 0, quantum: int = 20 * US, strict: bool = True):
        self.now = 0
        self.quantum, self.strict, self.seed = quantum, strict, seed
        self.rng = random.Random(seed)
        self.chips: list = []
        self.active = None                       # the chip that is executing
        self.missing: Counter[str] = Counter()   # hardware that was used and isn't modelled
        self.misuse: Counter[str] = Counter()    # things the real chip would ignore or get wrong
        self.assumed: set[str] = set()           # rows of docs/assumptions.md this run relied on
        self._queue: list[tuple[int, int, Callable[[], None]]] = []
        self._count = 0

    @property
    def time(self) -> int:
        """Now, as seen by whoever is asking."""
        return self.active.t if self.active else self.now

    def at(self, when: int, action: Callable[[], None]) -> None:
        self._count += 1
        heapq.heappush(self._queue, (when, self._count, action))
        if self.active and when < self.active.limit:
            self.active.limit = when

    def after(self, delay: int, action: Callable[[], None]) -> None:
        self.at(self.time + delay, action)

    def every(self, period: int, action: Callable[[], None], first: int = 0) -> None:
        def again() -> None:
            action()
            self.after(period, again)
        self.after(first, again)

    def lacks(self, what: str) -> None:
        self.missing[what] += 1
        if self.strict:
            raise Unmodelled(what)

    def run(self, duration: int) -> World:
        end = self.now + duration
        while True:
            horizon = min(end, self._queue[0][0]) if self._queue else end
            behind = [c for c in self.chips if c.running and c.t < horizon]
            if behind:
                chip = min(behind, key=lambda c: c.t)
                others = min((c.t for c in self.chips if c.running and c is not chip), default=horizon)
                self.active = chip
                try:
                    chip.run(min(horizon, max(others, chip.t) + self.quantum))
                finally:
                    self.active = None
                continue
            self.now = max(self.now, horizon)
            if not self._queue or self._queue[0][0] > end:
                return self
            heapq.heappop(self._queue)[2]()
