"""CLI lifecycle tests: start / status / stop / restart."""
from __future__ import annotations

import os
import signal
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from miragepot.scripts.miragepot import (
    _pid_is_running,
    _read_pidfile,
    _remove_pidfile,
    _restart,
    _start_daemon,
    _status,
    _stop,
    _write_pidfile,
    build_parser,
    main,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _args(command: str, config: str | None = None):
    parser = build_parser()
    argv = [command]
    if config:
        argv += ["-c", config]
    return parser.parse_args(argv)


def _make_cfg(tmp_path: Path, port: int = 19922) -> str:
    cfg = tmp_path / "miragepot.cfg"
    pidfile = tmp_path / "miragepot.pid"
    cfg.write_text(
        f"[ssh]\nlisten_port = {port}\n"
        f"[honeypot]\npidfile = {pidfile}\n",
        encoding="utf-8",
    )
    return str(cfg)


# ---------------------------------------------------------------------------
# _status
# ---------------------------------------------------------------------------

class TestStatus:
    def test_not_running_when_no_pidfile(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        rc = _status(_args("status", cfg))
        assert rc == 1
        assert "not running" in capsys.readouterr().out

    def test_running_when_process_alive(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        args = _args("status", cfg)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        _write_pidfile(pidfile, os.getpid())  # current process is "alive"
        rc = _status(args)
        assert rc == 0
        assert str(os.getpid()) in capsys.readouterr().out

    def test_stale_pidfile(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        args = _args("status", cfg)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        # PID 999999999 almost certainly does not exist
        _write_pidfile(pidfile, 999999999)
        rc = _status(args)
        assert rc == 1
        assert "pidfile exists" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# _stop
# ---------------------------------------------------------------------------

class TestStop:
    def test_stop_not_running(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        rc = _stop(_args("stop", cfg))
        assert rc == 1
        assert "not running" in capsys.readouterr().out

    def test_stop_stale_pidfile_cleaned(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        _write_pidfile(pidfile, 999999999)
        rc = _stop(_args("stop", cfg))
        assert rc == 0
        assert not pidfile.exists()

    def test_stop_sends_sigterm(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        _write_pidfile(pidfile, os.getpid())
        with patch("os.kill") as mock_kill:
            rc = _stop(_args("stop", cfg))
        assert rc == 0
        # os.kill is also called with signal 0 by _pid_is_running; assert SIGTERM was sent
        mock_kill.assert_any_call(os.getpid(), signal.SIGTERM)


# ---------------------------------------------------------------------------
# _start_daemon
# ---------------------------------------------------------------------------

class TestStartDaemon:
    def test_rejects_duplicate_start(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        _write_pidfile(pidfile, os.getpid())
        rc = _start_daemon(_args("start", cfg))
        assert rc == 1
        assert "already running" in capsys.readouterr().out

    def test_daemonize_called_on_fresh_start(self, tmp_path):
        cfg = _make_cfg(tmp_path)
        with (
            patch("miragepot.scripts.miragepot._daemonize") as mock_daemonize,
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _start_daemon(_args("start", cfg))
        assert rc == 0
        mock_daemonize.assert_called_once()


# ---------------------------------------------------------------------------
# _restart
# ---------------------------------------------------------------------------

class TestRestart:
    def test_restart_when_not_running_starts_daemon(self, tmp_path):
        cfg = _make_cfg(tmp_path)
        with (
            patch("miragepot.scripts.miragepot._daemonize"),
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _restart(_args("restart", cfg))
        assert rc == 0

    def test_restart_stops_then_starts(self, tmp_path, capsys):
        cfg = _make_cfg(tmp_path)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        _write_pidfile(pidfile, os.getpid())

        with (
            patch("os.kill"),
            # Called order: (1) _restart checks current pid, (2) loop waits for exit,
            # (3) _start_daemon checks for duplicate before daemonizing
            patch("miragepot.scripts.miragepot._pid_is_running", side_effect=[True, False, False]),
            patch("miragepot.scripts.miragepot._daemonize"),
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _restart(_args("restart", cfg))
        assert rc == 0

    def test_restart_cleans_stale_pidfile(self, tmp_path):
        cfg = _make_cfg(tmp_path)
        from miragepot.core.config import load_config
        pidfile = load_config(cfg).honeypot.pidfile
        _write_pidfile(pidfile, 999999999)  # stale
        with (
            patch("miragepot.scripts.miragepot._daemonize"),
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _restart(_args("restart", cfg))
        assert rc == 0
        # pidfile cleaned before re-start
        assert not pidfile.exists()


# ---------------------------------------------------------------------------
# build_parser / main routing
# ---------------------------------------------------------------------------

class TestParser:
    def test_choices_include_restart(self):
        parser = build_parser()
        action = next(a for a in parser._actions if hasattr(a, "choices") and a.choices)
        assert "restart" in action.choices
        assert "start" in action.choices
        assert "stop" in action.choices
        assert "status" in action.choices
        assert "run" in action.choices

    def test_main_routes_run(self):
        with patch("miragepot.scripts.miragepot._run_server", return_value=0) as m:
            main(["run"])
        m.assert_called_once()

    def test_main_routes_start(self):
        with patch("miragepot.scripts.miragepot._start_daemon", return_value=0) as m:
            main(["start"])
        m.assert_called_once()

    def test_main_routes_stop(self):
        with patch("miragepot.scripts.miragepot._stop", return_value=0) as m:
            main(["stop"])
        m.assert_called_once()

    def test_main_routes_status(self):
        with patch("miragepot.scripts.miragepot._status", return_value=0) as m:
            main(["status"])
        m.assert_called_once()

    def test_main_routes_restart(self):
        with patch("miragepot.scripts.miragepot._restart", return_value=0) as m:
            main(["restart"])
        m.assert_called_once()
