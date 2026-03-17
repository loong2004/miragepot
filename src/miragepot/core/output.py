from __future__ import annotations

from abc import ABC, abstractmethod

from miragepot.core.events import EventLogger


class Output(ABC):
    """Base observer for event outputs."""

    def __init__(self, event_logger: EventLogger) -> None:
        self.event_logger = event_logger
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        self.event_logger.add_observer(self.emit)
        self._started = True

    def stop(self) -> None:
        if not self._started:
            return
        self.event_logger.remove_observer(self.emit)
        self._started = False

    def emit(self, event: dict) -> None:
        self.write(event)

    @abstractmethod
    def write(self, event: dict) -> None:
        raise NotImplementedError
