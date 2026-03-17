from __future__ import annotations

from typing import Any

import requests
from twisted.internet import defer, threads

from miragepot.core.config import HoneypotConfig, LLMConfig
from miragepot.core.events import EventLogger


def _safe_text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    return str(value)


class OpenAICompatibleLLMClient:
    """OpenAI-compatible chat completion client used by all shell sessions."""

    def __init__(
        self,
        llm_config: LLMConfig,
        honeypot_config: HoneypotConfig,
        event_logger: EventLogger,
    ) -> None:
        self.config = llm_config
        self.honeypot = honeypot_config
        self.event_logger = event_logger

    def complete(
        self,
        *,
        session_id: str,
        username: str,
        hostname: str,
        cwd: str,
        command: str,
        history: list[dict[str, str]],
    ) -> defer.Deferred[str]:
        messages = self._build_messages(
            username=username,
            hostname=hostname,
            cwd=cwd,
            command=command,
            history=history,
        )

        self.event_logger.emit(
            "miragepot.llm.request",
            session=session_id,
            username=username,
            command=command,
            model=self.config.model,
        )

        d: defer.Deferred[str] = threads.deferToThread(self._request_completion, messages)
        d.addCallback(self._on_success, session_id)
        d.addErrback(self._on_error, session_id)
        return d

    def _on_success(self, response_text: str, session_id: str) -> str:
        self.event_logger.emit(
            "miragepot.llm.response",
            session=session_id,
            output=response_text,
            output_size=len(response_text),
        )
        return response_text

    def _on_error(self, err, session_id: str) -> str:
        self.event_logger.emit(
            "miragepot.llm.error",
            session=session_id,
            error=_safe_text(getattr(err, "value", err)),
        )
        return self.config.fallback_response

    def _build_messages(
        self,
        *,
        username: str,
        hostname: str,
        cwd: str,
        command: str,
        history: list[dict[str, str]],
    ) -> list[dict[str, str]]:
        system_prompt = (
            "You are a Linux shell running inside an SSH honeypot. "
            "Return only terminal output text for the command. "
            "Do not explain your reasoning. "
            f"Host: {hostname}. User: {username}. Current directory: {cwd}."
        )

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        window = max(0, self.honeypot.history_window)

        if window:
            for item in history[-window:]:
                user_cmd = item.get("command", "")
                assistant_output = item.get("response", "")
                if user_cmd:
                    messages.append({"role": "user", "content": user_cmd})
                if assistant_output:
                    messages.append({"role": "assistant", "content": assistant_output})

        messages.append({"role": "user", "content": command})
        return messages

    def _request_completion(self, messages: list[dict[str, str]]) -> str:
        endpoint = f"{self.config.base_url.rstrip('/')}/{self.config.path.lstrip('/')}"

        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        payload = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
        }

        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=self.config.request_timeout,
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"LLM request failed with status {response.status_code}: {response.text[:200]}"
            )

        data = response.json()
        content = self._extract_content(data)
        if not content.strip():
            return self.config.fallback_response
        return content

    def _extract_content(self, payload: dict[str, Any]) -> str:
        choices = payload.get("choices", [])
        if not choices:
            raise RuntimeError("LLM response does not contain choices")

        message = choices[0].get("message", {})
        content = message.get("content", "")

        if isinstance(content, str):
            return content

        if isinstance(content, list):
            texts: list[str] = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    texts.append(str(block.get("text", "")))
            return "\n".join([t for t in texts if t])

        raise RuntimeError("Unsupported content format in LLM response")
