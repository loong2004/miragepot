"""CLI lifecycle tests: start / status / stop / restart."""
from __future__ import annotations

import os
import signal
from pathlib import Path
from unittest.mock import MagicMock, patch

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

def _args(command: str):
    return build_parser().parse_args([command])


def _fake_config(tmp_path: Path, port: int = 19922):
    """Return a MagicMock MirageConfig whose pidfile lives in tmp_path."""
    cfg = MagicMock()
    cfg.honeypot.pidfile = tmp_path / "miragepot.pid"
    cfg.ssh.listen_host = "0.0.0.0"
    cfg.ssh.listen_port = port
    return cfg


# ---------------------------------------------------------------------------
# _status
# ---------------------------------------------------------------------------

class TestStatus:
    def test_not_running_when_no_pidfile(self, tmp_path, capsys):
        with patch("miragepot.scripts.miragepot.load_config", return_value=_fake_config(tmp_path)):
            rc = _status(_args("status"))
        assert rc == 1
        assert "not running" in capsys.readouterr().out

    def test_running_when_process_alive(self, tmp_path, capsys):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, os.getpid())
        with patch("miragepot.scripts.miragepot.load_config", return_value=cfg):
            rc = _status(_args("status"))
        assert rc == 0
        assert str(os.getpid()) in capsys.readouterr().out

    def test_stale_pidfile(self, tmp_path, capsys):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, 999999999)
        with patch("miragepot.scripts.miragepot.load_config", return_value=cfg):
            rc = _status(_args("status"))
        assert rc == 1
        assert "pidfile exists" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# _stop
# ---------------------------------------------------------------------------

class TestStop:
    def test_stop_not_running(self, tmp_path, capsys):
        with patch("miragepot.scripts.miragepot.load_config", return_value=_fake_config(tmp_path)):
            rc = _stop(_args("stop"))
        assert rc == 1
        assert "not running" in capsys.readouterr().out

    def test_stop_stale_pidfile_cleaned(self, tmp_path, capsys):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, 999999999)
        with patch("miragepot.scripts.miragepot.load_config", return_value=cfg):
            rc = _stop(_args("stop"))
        assert rc == 0
        assert not cfg.honeypot.pidfile.exists()

    def test_stop_sends_sigterm(self, tmp_path, capsys):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, os.getpid())
        with (
            patch("miragepot.scripts.miragepot.load_config", return_value=cfg),
            patch("os.kill") as mock_kill,
        ):
            rc = _stop(_args("stop"))
        assert rc == 0
        mock_kill.assert_any_call(os.getpid(), signal.SIGTERM)


# ---------------------------------------------------------------------------
# _start_daemon
# ---------------------------------------------------------------------------

class TestStartDaemon:
    def test_rejects_duplicate_start(self, tmp_path, capsys):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, os.getpid())
        with patch("miragepot.scripts.miragepot.load_config", return_value=cfg):
            rc = _start_daemon(_args("start"))
        assert rc == 1
        assert "already running" in capsys.readouterr().out

    def test_daemonize_called_on_fresh_start(self, tmp_path):
        cfg = _fake_config(tmp_path)
        with (
            patch("miragepot.scripts.miragepot.load_config", return_value=cfg),
            patch("miragepot.scripts.miragepot._daemonize") as mock_daemonize,
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _start_daemon(_args("start"))
        assert rc == 0
        mock_daemonize.assert_called_once()


# ---------------------------------------------------------------------------
# _restart
# ---------------------------------------------------------------------------

class TestRestart:
    def test_restart_when_not_running_starts_daemon(self, tmp_path):
        with (
            patch("miragepot.scripts.miragepot.load_config", return_value=_fake_config(tmp_path)),
            patch("miragepot.scripts.miragepot._daemonize"),
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _restart(_args("restart"))
        assert rc == 0

    def test_restart_stops_then_starts(self, tmp_path, capsys):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, os.getpid())
        with (
            patch("miragepot.scripts.miragepot.load_config", return_value=cfg),
            patch("os.kill"),
            patch("miragepot.scripts.miragepot._pid_is_running", side_effect=[True, False, False]),
            patch("miragepot.scripts.miragepot._daemonize"),
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _restart(_args("restart"))
        assert rc == 0

    def test_restart_cleans_stale_pidfile(self, tmp_path):
        cfg = _fake_config(tmp_path)
        _write_pidfile(cfg.honeypot.pidfile, 999999999)  # stale
        with (
            patch("miragepot.scripts.miragepot.load_config", return_value=cfg),
            patch("miragepot.scripts.miragepot._daemonize"),
            patch("miragepot.scripts.miragepot._run_server", return_value=0),
        ):
            rc = _restart(_args("restart"))
        assert rc == 0
        assert not cfg.honeypot.pidfile.exists()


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
