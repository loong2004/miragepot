from __future__ import annotations

import configparser
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HoneypotConfig:
    hostname: str
    banner: str
    authentication_timeout: int
    interactive_timeout: int
    history_window: int
    pidfile: Path


@dataclass(frozen=True)
class SSHConfig:
    listen_host: str
    listen_port: int
    version: str
    host_key_type: str
    host_key_path: Path


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    path: str
    api_key: str
    model: str
    max_tokens: int
    temperature: float
    request_timeout: int
    fallback_response: str


@dataclass(frozen=True)
class OutputConfig:
    jsonlog_path: Path
    mask_passwords: bool


@dataclass(frozen=True)
class MirageConfig:
    project_root: Path
    honeypot: HoneypotConfig
    ssh: SSHConfig
    llm: LLMConfig
    output: OutputConfig


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _env(section: str, key: str, default: str) -> str:
    env_key = f"MIRAGEPOT_{section}_{key}".upper().replace("-", "_")
    return os.getenv(env_key, default)


def _to_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_path(root: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (root / path).resolve()


def load_config(config_path: str | None = None) -> MirageConfig:
    root = _project_root()

    parser = configparser.ConfigParser()
    dist_path = root / "etc" / "miragepot.cfg.dist"
    parser.read(dist_path)

    cfg_path = (
        Path(config_path)
        if config_path
        else Path(os.getenv("MIRAGEPOT_CONFIG", root / "etc" / "miragepot.cfg"))
    )
    if cfg_path.exists():
        parser.read(cfg_path)

    hp = HoneypotConfig(
        hostname=_env(
            "honeypot",
            "hostname",
            parser.get("honeypot", "hostname", fallback="miragepot-node"),
        ),
        banner=_env(
            "honeypot",
            "banner",
            parser.get("honeypot", "banner", fallback="Ubuntu 22.04 LTS"),
        ),
        authentication_timeout=int(
            _env(
                "honeypot",
                "authentication_timeout",
                parser.get("honeypot", "authentication_timeout", fallback="120"),
            )
        ),
        interactive_timeout=int(
            _env(
                "honeypot",
                "interactive_timeout",
                parser.get("honeypot", "interactive_timeout", fallback="180"),
            )
        ),
        history_window=int(
            _env(
                "honeypot",
                "history_window",
                parser.get("honeypot", "history_window", fallback="10"),
            )
        ),
        pidfile=_resolve_path(
            root,
            _env(
                "honeypot",
                "pidfile",
                parser.get("honeypot", "pidfile", fallback="var/run/miragepot.pid"),
            ),
        ),
    )

    ssh = SSHConfig(
        listen_host=_env(
            "ssh", "listen_host", parser.get("ssh", "listen_host", fallback="0.0.0.0")
        ),
        listen_port=int(
            _env("ssh", "listen_port", parser.get("ssh", "listen_port", fallback="2222"))
        ),
        version=_env(
            "ssh",
            "version",
            parser.get("ssh", "version", fallback="SSH-2.0-OpenSSH_8.2p1 Ubuntu"),
        ),
        host_key_type=_env(
            "ssh",
            "host_key_type",
            parser.get("ssh", "host_key_type", fallback="ed25519"),
        ).lower(),
        host_key_path=_resolve_path(
            root,
            _env(
                "ssh",
                "host_key_path",
                parser.get(
                    "ssh", "host_key_path", fallback="var/lib/miragepot/ssh_host_ed25519_key"
                ),
            ),
        ),
    )

    llm = LLMConfig(
        base_url=_env(
            "llm", "base_url", parser.get("llm", "base_url", fallback="https://api.openai.com")
        ),
        path=_env("llm", "path", parser.get("llm", "path", fallback="/v1/chat/completions")),
        api_key=_env("llm", "api_key", parser.get("llm", "api_key", fallback="")),
        model=_env("llm", "model", parser.get("llm", "model", fallback="moonshot-v1-8k")),
        max_tokens=int(
            _env("llm", "max_tokens", parser.get("llm", "max_tokens", fallback="400"))
        ),
        temperature=float(
            _env("llm", "temperature", parser.get("llm", "temperature", fallback="0.4"))
        ),
        request_timeout=int(
            _env("llm", "request_timeout", parser.get("llm", "request_timeout", fallback="20"))
        ),
        fallback_response=_env(
            "llm",
            "fallback_response",
            parser.get("llm", "fallback_response", fallback="bash: command failed"),
        ),
    )

    output = OutputConfig(
        jsonlog_path=_resolve_path(
            root,
            _env(
                "output_jsonlog",
                "path",
                parser.get("output_jsonlog", "path", fallback="var/log/miragepot/events.jsonl"),
            ),
        ),
        mask_passwords=_to_bool(
            _env(
                "output_jsonlog",
                "mask_passwords",
                parser.get("output_jsonlog", "mask_passwords", fallback="true"),
            )
        ),
    )

    return MirageConfig(project_root=root, honeypot=hp, ssh=ssh, llm=llm, output=output)
