"""Seeded RNG with serialisable state.  All game randomness flows through here."""

from __future__ import annotations

import random
from typing import Any, Iterable, Sequence


class GameRNG:
    """Deterministic wrapper around ``random.Random``.

    The full Mersenne Twister state is exposed via :meth:`get_state` /
    :meth:`from_state` so saves can capture and restore the exact stream.
    """

    def __init__(self, seed: int = 0) -> None:
        self._rng = random.Random(seed)

    # ----------------------------------------------------------- stream ----
    def random(self) -> float:
        return self._rng.random()

    def randint(self, a: int, b: int) -> int:
        return self._rng.randint(a, b)

    def randbelow(self, n: int) -> int:
        if n <= 0:
            raise ValueError("randbelow requires n > 0")
        return self._rng.randrange(n)

    def uniform(self, a: float, b: float) -> float:
        return self._rng.uniform(a, b)

    def choice(self, seq: Sequence[Any]) -> Any:
        return self._rng.choice(seq)

    def shuffle(self, seq: list[Any]) -> None:
        self._rng.shuffle(seq)

    def sample(self, seq: Sequence[Any], k: int) -> list[Any]:
        return self._rng.sample(list(seq), k)

    # ------------------------------------------------------------ state ----
    def get_state(self) -> list[Any]:
        version, ints, gauss = self._rng.getstate()
        return [version, [int(i) for i in ints], gauss]

    def set_state(self, state: Iterable[Any]) -> None:
        version, ints, gauss = state
        self._rng.setstate((int(version), tuple(int(i) for i in ints), gauss))

    @classmethod
    def from_state(cls, state: Iterable[Any]) -> "GameRNG":
        rng = cls.__new__(cls)
        rng._rng = random.Random()
        rng.set_state(state)
        return rng
