from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

EventObserver = Callable[[dict], None]


class EventLogger:
    """Simple event bus used by outputs and runtime components."""

    def __init__(self) -> None:
        self._observers: list[EventObserver] = []

    def add_observer(self, observer: EventObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def remove_observer(self, observer: EventObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def emit(self, eventid: str, **fields: object) -> dict:
        event = {
            "eventid": eventid,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        event.update(fields)

        for observer in list(self._observers):
            try:
                observer(dict(event))
            except Exception:
                # Logging must never crash the honeypot runtime.
                continue
        return event
