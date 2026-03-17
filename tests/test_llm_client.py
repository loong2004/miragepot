from __future__ import annotations

from pathlib import Path

from miragepot.core.config import HoneypotConfig, LLMConfig
from miragepot.core.events import EventLogger
from miragepot.llm.llm import OpenAICompatibleLLMClient


def make_client(history_window: int = 3) -> OpenAICompatibleLLMClient:
    honeypot_cfg = HoneypotConfig(
        hostname="miragepot",
        banner="Ubuntu",
        authentication_timeout=120,
        interactive_timeout=180,
        history_window=history_window,
        pidfile=Path("/tmp/miragepot.pid"),
    )
    llm_cfg = LLMConfig(
        base_url="https://api.openai.com",
        path="/v1/chat/completions",
        api_key="unit-test",
        model="gpt-4o-mini",
        max_tokens=100,
        temperature=0.1,
        request_timeout=5,
        fallback_response="fallback",
    )
    return OpenAICompatibleLLMClient(llm_cfg, honeypot_cfg, EventLogger())


def test_build_messages_respects_history_window() -> None:
    client = make_client(history_window=3)
    history = [{"command": f"cmd-{i}", "response": f"out-{i}"} for i in range(20)]

    messages = client._build_messages(
        username="root",
        hostname="miragepot",
        cwd="/",
        command="uname -a",
        history=history,
    )

    assert messages[0]["role"] == "system"
    assert messages[-1]["content"] == "uname -a"
    assert messages[1]["content"] == "cmd-17"
    assert len(messages) == 8


def test_extract_content_from_text_blocks() -> None:
    client = make_client()
    payload = {
        "choices": [
            {
                "message": {
                    "content": [
                        {"type": "text", "text": "line one"},
                        {"type": "text", "text": "line two"},
                    ]
                }
            }
        ]
    }

    assert client._extract_content(payload) == "line one\nline two"
