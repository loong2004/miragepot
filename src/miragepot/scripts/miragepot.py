from __future__ import annotations

import argparse
import errno
import os
import signal
import sys
from pathlib import Path

from twisted.internet import reactor

from miragepot.core.config import load_config
from miragepot.service import MiragePotService


def _read_pidfile(pidfile: Path) -> int | None:
    if not pidfile.exists():
        return None
    try:
        return int(pidfile.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def _pid_is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError as exc:
        if exc.errno == errno.ESRCH:
            return False
        if exc.errno == errno.EPERM:
            return True
        return False
    return True


def _write_pidfile(pidfile: Path, pid: int) -> None:
    pidfile.parent.mkdir(parents=True, exist_ok=True)
    pidfile.write_text(f"{pid}\n", encoding="utf-8")


def _remove_pidfile(pidfile: Path) -> None:
    if pidfile.exists():
        pidfile.unlink()


def _run_server(args) -> int:
    config = load_config(args.config)
    pidfile = config.honeypot.pidfile

    current_pid = _read_pidfile(pidfile)
    if current_pid is not None and _pid_is_running(current_pid):
        print(f"MiragePot already running with PID {current_pid}")
        return 1

    service = MiragePotService(config)
    service.start()
    _write_pidfile(pidfile, os.getpid())

    def _graceful_stop(_signum=None, _frame=None) -> None:
        if reactor.running:
            reactor.stop()

    signal.signal(signal.SIGINT, _graceful_stop)
    signal.signal(signal.SIGTERM, _graceful_stop)

    reactor.addSystemEventTrigger("before", "shutdown", service.stop)
    reactor.addSystemEventTrigger("after", "shutdown", _remove_pidfile, pidfile)

    print(f"MiragePot listening on {config.ssh.listen_host}:{config.ssh.listen_port}")
    reactor.run()
    return 0


def _status(args) -> int:
    config = load_config(args.config)
    pid = _read_pidfile(config.honeypot.pidfile)

    if pid is None:
        print("MiragePot is not running")
        return 1

    if _pid_is_running(pid):
        print(f"MiragePot is running (PID {pid})")
        return 0

    print(f"MiragePot pidfile exists but process {pid} is not running")
    return 1


def _stop(args) -> int:
    config = load_config(args.config)
    pid = _read_pidfile(config.honeypot.pidfile)

    if pid is None:
        print("MiragePot is not running")
        return 1

    if not _pid_is_running(pid):
        _remove_pidfile(config.honeypot.pidfile)
        print(f"Removed stale pidfile for process {pid}")
        return 0

    os.kill(pid, signal.SIGTERM)
    print(f"Sent SIGTERM to MiragePot process {pid}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="miragepot")
    parser.add_argument(
        "command",
        nargs="?",
        choices=["run", "start", "status", "stop"],
        default="run",
    )
    parser.add_argument("-c", "--config", help="Path to miragepot.cfg")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in {"run", "start"}:
        return _run_server(args)
    if args.command == "status":
        return _status(args)
    return _stop(args)


if __name__ == "__main__":
    sys.exit(main())
