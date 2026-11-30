"""Typed in-process event bus (pub/sub)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable

EventName = str
Handler = Callable[[dict], None]


@dataclass
class EventBus:
    subscribers: dict[EventName, list[Handler]] = field(
        default_factory=lambda: defaultdict(list))
    history: list[tuple[EventName, dict]] = field(default_factory=list)
    history_limit: int = 200

    def subscribe(self, event: EventName, handler: Handler) -> None:
        self.subscribers[event].append(handler)

    def publish(self, event: EventName, payload: dict | None = None) -> None:
        data = payload or {}
        self.history.append((event, data))
        if len(self.history) > self.history_limit:
            del self.history[: len(self.history) - self.history_limit]
        for handler in self.subscribers.get(event, []):
            handler(data)

    def clear(self) -> None:
        self.subscribers.clear()
        self.history.clear()


UNIT_DIED = "UnitDied"
CITY_CAPTURED = "CityCaptured"
CITY_FOUNDED = "CityFounded"
TECH_RESEARCHED = "TechResearched"
WAR_DECLARED = "WarDeclared"
PEACE_MADE = "PeaceMade"
WONDER_COMPLETED = "WonderCompleted"
RUIN_LOOTED = "RuinLooted"
