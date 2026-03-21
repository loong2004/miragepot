from __future__ import annotations

import posixpath
import re

from twisted.conch import recvline
from twisted.conch.insults import insults
from twisted.internet import error
from twisted.python import failure


def strip_markdown(text: str) -> str:
    cleaned = re.sub(r"```[\w-]*\n?", "", text)
    cleaned = cleaned.replace("```", "")
    cleaned = cleaned.replace("`", "")
    return cleaned.strip()


class MirageInteractiveProtocol(recvline.HistoricRecvLine):
    """Interactive shell protocol backed entirely by an LLM."""

    def __init__(self, avatar) -> None:
        super().__init__()
        self.avatar = avatar
        self.hostname = avatar.hostname
        self.cwd = "/"
        self.history: list[dict[str, str]] = []
        self.busy = False

    def connectionMade(self) -> None:
        super().connectionMade()

        banner = self.avatar.config.honeypot.banner.strip()
        if banner:
            self.terminal.write(banner.encode("utf-8", errors="ignore") + b"\r\n")

        self.avatar.event_logger.emit(
            "miragepot.session.shell_opened",
            session=self.avatar.session_id,
            username=self.avatar.username,
            src_ip=self.avatar.src_ip,
            src_port=self.avatar.src_port,
            dst_ip=self.avatar.dst_ip,
            dst_port=self.avatar.dst_port,
        )
        self._show_prompt()

    def lineReceived(self, line: bytes) -> None:
        command = line.decode("utf-8", errors="ignore").strip()

        if self.busy:
            self.terminal.write(b"system: previous command is still running\r\n")
            self._show_prompt()
            return

        if not command:
            self._show_prompt()
            return

        self.avatar.event_logger.emit(
            "miragepot.command.input",
            session=self.avatar.session_id,
            username=self.avatar.username,
            input=command,
            cwd=self.cwd,
            mode="interactive",
        )

        if command in {"exit", "logout", "quit"}:
            self.terminal.write(b"logout\r\n")
            done = failure.Failure(error.ProcessTerminated(exitCode=0))
            self.terminal.transport.processEnded(done)
            return

        if self._handle_builtin_command(command):
            self._show_prompt()
            return

        self.busy = True
        d = self.avatar.llm_client.complete(
            session_id=self.avatar.session_id,
            username=self.avatar.username,
            hostname=self.hostname,
            cwd=self.cwd,
            command=command,
            history=self.history,
        )
        d.addCallback(self._on_response, command)
        d.addErrback(self._on_error, command)

    def _on_response(self, response: str, command: str) -> None:
        cleaned = strip_markdown(response)
        if cleaned:
            for row in cleaned.splitlines():
                self.terminal.write(row.encode("utf-8", errors="ignore") + b"\r\n")

        self.history.append({"command": command, "response": cleaned})
        limit = max(0, self.avatar.config.honeypot.history_window)
        if limit and len(self.history) > limit:
            self.history = self.history[-limit:]

        self.busy = False
        self._show_prompt()

    def _on_error(self, err, command: str):
        self.avatar.event_logger.emit(
            "miragepot.command.error",
            session=self.avatar.session_id,
            command=command,
            error=str(getattr(err, "value", err)),
        )
        self.terminal.write(
            self.avatar.config.llm.fallback_response.encode("utf-8", errors="ignore") + b"\r\n"
        )
        self.busy = False
        self._show_prompt()
        return None

    def _handle_builtin_command(self, command: str) -> bool:
        parts = command.split(maxsplit=1)
        if not parts:
            return False

        name = parts[0]

        if name == "clear":
            self.terminal.write(b"\x1b[2J\x1b[H")
            return True

        if name == "pwd":
            self.terminal.write(self.cwd.encode("utf-8", errors="ignore") + b"\r\n")
            return True

        if name == "cd":
            home = "/root" if self.avatar.username == "root" else f"/home/{self.avatar.username}"
            target = parts[1].strip() if len(parts) > 1 else ""

            if not target or target == "~":
                new_cwd = home
            elif target.startswith("/"):
                new_cwd = posixpath.normpath(target)
            else:
                new_cwd = posixpath.normpath(posixpath.join(self.cwd, target))

            if not new_cwd.startswith("/"):
                new_cwd = "/" + new_cwd

            self.cwd = new_cwd
            return True

        return False

    def _show_prompt(self) -> None:
        marker = "#" if self.avatar.username == "root" else "$"
        prompt = f"{self.avatar.username}@{self.hostname}:{self.cwd}{marker} "
        self.terminal.write(prompt.encode("utf-8", errors="ignore"))


class MirageExecProtocol(insults.TerminalProtocol):
    """Protocol for one-shot SSH exec commands."""

    def __init__(self, avatar, raw_command: bytes) -> None:
        self.avatar = avatar
        self.command = raw_command.decode("utf-8", errors="ignore").strip()

    def connectionMade(self) -> None:
        if not self.command:
            self._finish(0)
            return

        self.avatar.event_logger.emit(
            "miragepot.command.input",
            session=self.avatar.session_id,
            username=self.avatar.username,
            input=self.command,
            cwd="/",
            mode="exec",
        )

        d = self.avatar.llm_client.complete(
            session_id=self.avatar.session_id,
            username=self.avatar.username,
            hostname=self.avatar.hostname,
            cwd="/",
            command=self.command,
            history=[],
        )
        d.addCallback(self._on_response)
        d.addErrback(self._on_error)

    def _on_response(self, response: str) -> None:
        cleaned = strip_markdown(response)
        if cleaned:
            for row in cleaned.splitlines():
                self.terminal.write(row.encode("utf-8", errors="ignore") + b"\r\n")
        self._finish(0)

    def _on_error(self, err):
        self.avatar.event_logger.emit(
            "miragepot.command.error",
            session=self.avatar.session_id,
            command=self.command,
            error=str(getattr(err, "value", err)),
        )
        self.terminal.write(
            self.avatar.config.llm.fallback_response.encode("utf-8", errors="ignore") + b"\r\n"
        )
        self._finish(1)
        return None

    def _finish(self, exit_code: int) -> None:
        done = failure.Failure(error.ProcessTerminated(exitCode=exit_code))
        self.terminal.transport.processEnded(done)
