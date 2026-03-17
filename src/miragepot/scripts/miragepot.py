from __future__ import annotations

import argparse
import errno
import os
import signal
import sys
import time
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


def _daemonize() -> None:
    """Double-fork daemonization: detach from terminal and become a background process."""
    # First fork: parent exits so child becomes session leader candidate
    if os.fork() != 0:
        os._exit(0)

    os.setsid()
    os.umask(0o022)

    # Second fork: ensure daemon cannot reacquire a controlling terminal
    if os.fork() != 0:
        os._exit(0)

    # Redirect stdin/stdout/stderr to /dev/null; events still flow to events.jsonl
    devnull_fd = os.open(os.devnull, os.O_RDWR)
    os.dup2(devnull_fd, 0)
    os.dup2(devnull_fd, 1)
    os.dup2(devnull_fd, 2)
    if devnull_fd > 2:
        os.close(devnull_fd)


def _run_server(args) -> int:
    config = load_config(None)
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


def _start_daemon(args) -> int:
    """Start MiragePot as a background daemon."""
    # Check for already-running instance before forking to give feedback in the current terminal
    config = load_config(None)
    current_pid = _read_pidfile(config.honeypot.pidfile)
    if current_pid is not None and _pid_is_running(current_pid):
        print(f"MiragePot already running with PID {current_pid}")
        return 1

    print(f"Starting MiragePot in background (port {config.ssh.listen_port})...")
    _daemonize()
    # From here we are in the daemon child — re-use the foreground server logic
    return _run_server(args)


def _restart(args) -> int:
    """Stop the running instance (if any) then start a new daemon."""
    config = load_config(None)
    pid = _read_pidfile(config.honeypot.pidfile)

    if pid is not None and _pid_is_running(pid):
        os.kill(pid, signal.SIGTERM)
        print(f"Sent SIGTERM to MiragePot process {pid}, waiting for it to stop...")
        # Wait up to 10 seconds for the process to exit
        for _ in range(100):
            time.sleep(0.1)
            if not _pid_is_running(pid):
                break
        else:
            print(f"Process {pid} did not stop within 10 seconds")
            return 1
    elif pid is not None:
        # Stale pidfile
        _remove_pidfile(config.honeypot.pidfile)

    return _start_daemon(args)


def _status(args) -> int:
    config = load_config(None)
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
    config = load_config(None)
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
    parser = argparse.ArgumentParser(
        prog="miragepot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="MiragePot — SSH honeypot backed by an LLM",
        epilog=(
            "Commands:\n"
            "  miragepot start    Start MiragePot in the background\n"
            "  miragepot status   Show whether MiragePot is running\n"
            "  miragepot stop     Stop the running MiragePot process\n"
            "  miragepot restart  Restart MiragePot\n"
            "  miragepot run      Run in the foreground (for debugging)"
        ),
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=["run", "start", "status", "stop", "restart"],
        default="run",
        metavar="command",
        help=argparse.SUPPRESS,
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        return _run_server(args)
    if args.command == "start":
        return _start_daemon(args)
    if args.command == "status":
        return _status(args)
    if args.command == "restart":
        return _restart(args)
    return _stop(args)


if __name__ == "__main__":
    sys.exit(main())
