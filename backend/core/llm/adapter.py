"""Provider-agnostic structured LLM calls.

Every call is a forced tool call whose input must match a JSON schema. Responses are cached by
(model, prompt version, system, user, schema); the cache, not sampling settings, is what makes
re-runs deterministic (the current SDK exposes no temperature parameter).

The pipeline never requires an LLM: callers catch `LLMUnavailable` and fall back to deterministic
extraction (or leave the item unresolved).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, Protocol

Role = Literal["classify", "extract", "reason"]


class LLMUnavailable(RuntimeError):
    """No provider configured / reachable."""


class LLMClient(Protocol):
    name: str

    def structured(
        self,
        *,
        task: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        role: Role = "extract",
        prompt_version: str = "v1",
    ) -> dict[str, Any]: ...


class DiskCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        p = self._path(key)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def put(self, key: str, value: dict[str, Any]) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def cache_key(model: str, prompt_version: str, system: str, user: str, schema: dict[str, Any]) -> str:
    blob = json.dumps([model, prompt_version, system, user, schema], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


class NullClient:
    name = "none"

    def structured(self, **_: Any) -> dict[str, Any]:
        raise LLMUnavailable("no LLM provider configured (set LLM_PROVIDER and ANTHROPIC_API_KEY)")


class FakeClient:
    """Test double: `responder(task, user) -> dict`. Records calls."""

    name = "fake"

    def __init__(self, responder: Callable[[str, str], dict[str, Any]]) -> None:
        self.responder = responder
        self.calls: list[tuple[str, str]] = []

    def structured(
        self,
        *,
        task: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        role: Role = "extract",
        prompt_version: str = "v1",
    ) -> dict[str, Any]:
        self.calls.append((task, user))
        return self.responder(task, user)


class AnthropicClient:
    name = "anthropic"

    def __init__(
        self, api_key: str, models: dict[Role, str], cache: DiskCache | None = None, max_tokens: int = 4096
    ) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key, max_retries=3)
        self.models, self.cache, self.max_tokens = models, cache, max_tokens

    def structured(
        self,
        *,
        task: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        role: Role = "extract",
        prompt_version: str = "v1",
    ) -> dict[str, Any]:
        import anthropic

        model = self.models[role]
        key = cache_key(model, prompt_version, system, user, schema)
        if self.cache and (hit := self.cache.get(key)) is not None:
            return hit
        try:
            msg = self._client.messages.create(
                model=model,
                max_tokens=self.max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                tools=[{"name": task, "description": f"Return the {task} result.", "input_schema": schema}],
                tool_choice={"type": "tool", "name": task},
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailable(str(exc)) from exc
        out = next((b.input for b in msg.content if b.type == "tool_use"), None)
        if not isinstance(out, dict):
            raise ValueError(f"{task}: model returned no structured output")
        if self.cache:
            self.cache.put(key, out)
        return out


def make_client(provider: str, api_key: str, models: dict[Role, str], cache_dir: Path | None) -> LLMClient:
    if provider == "anthropic" and api_key:
        return AnthropicClient(api_key, models, DiskCache(cache_dir) if cache_dir else None)
    return NullClient()
