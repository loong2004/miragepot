from __future__ import annotations

from miragepot.core.config import load_config


def test_load_config_file_override(tmp_path) -> None:
    cfg = tmp_path / "miragepot.cfg"
    cfg.write_text(
        "[ssh]\nlisten_port = 2200\n[llm]\napi_key = test-key\n",
        encoding="utf-8",
    )

    loaded = load_config(str(cfg))

    assert loaded.ssh.listen_port == 2200
    assert loaded.llm.api_key == "test-key"


def test_env_override(tmp_path, monkeypatch) -> None:
    cfg = tmp_path / "miragepot.cfg"
    cfg.write_text("[ssh]\nlisten_port = 2222\n", encoding="utf-8")

    monkeypatch.setenv("MIRAGEPOT_SSH_LISTEN_PORT", "2300")
    loaded = load_config(str(cfg))

    assert loaded.ssh.listen_port == 2300
