from __future__ import annotations

import json
from pathlib import Path

from miragepot.core.events import EventLogger
from miragepot.core.output import Output


class JsonLogOutput(Output):
    """Write events to a JSONL file."""

    def __init__(self, event_logger: EventLogger, path: Path, mask_passwords: bool = True) -> None:
        super().__init__(event_logger)
        self.path = path
        self.mask_passwords = mask_passwords
        self._fp = None

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fp = self.path.open("a", encoding="utf-8")
        super().start()

    def stop(self) -> None:
        super().stop()
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def write(self, event: dict) -> None:
        if self._fp is None:
            return

        payload = dict(event)
        if self.mask_passwords and "password" in payload:
            payload["password"] = "***"

        self._fp.write(json.dumps(payload, ensure_ascii=True) + "\n")
        self._fp.flush()
