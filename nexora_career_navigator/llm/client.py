"""Anthropic structured output with retries and a deterministic offline fallback."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Protocol, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)
load_dotenv()
T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    """Interface implemented by live and mock model providers."""

    def generate(self, prompt: str, schema: dict[str, Any]) -> Any: ...


class MockLLM:
    """Small predictable fallback that makes the application run offline."""

    def generate(self, prompt: str, schema: dict[str, Any]) -> Any:
        del prompt
        return _empty_for_schema(schema)


def _empty_for_schema(schema: dict[str, Any]) -> Any:
    """Produce a conservative JSON skeleton for common JSON-schema types."""
    kind = schema.get("type")
    if kind == "object":
        return {
            name: _empty_for_schema(value)
            for name, value in schema.get("properties", {}).items()
            if name in schema.get("required", [])
        }
    if kind == "array":
        return []
    if kind == "string":
        return ""
    if kind == "integer":
        return 0
    if kind == "number":
        return 0
    if kind == "boolean":
        return False
    if "anyOf" in schema:
        return _empty_for_schema(schema["anyOf"][0])
    return None


class AnthropicProvider:
    """Use Anthropic's tool input schema to constrain generated JSON."""

    def __init__(self, api_key: str, model: str) -> None:
        from anthropic import Anthropic

        self.client = Anthropic(api_key=api_key)
        self.model = model

    def generate(self, prompt: str, schema: dict[str, Any]) -> Any:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
            tools=[{"name": "structured_result", "description": "Return validated JSON.", "input_schema": schema}],
            tool_choice={"type": "tool", "name": "structured_result"},
        )
        for block in response.content:
            if getattr(block, "type", None) == "tool_use":
                return block.input
        raise ValueError("The model returned no structured result.")


class StructuredLLM:
    """Select provider and validate schema-constrained results with retries."""

    def __init__(self, provider: LLMProvider | None = None, retries: int = 2) -> None:
        if provider is not None:
            self.provider = provider
        elif os.getenv("ANTHROPIC_API_KEY"):
            self.provider = AnthropicProvider(
                os.environ["ANTHROPIC_API_KEY"],
                os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest"),
            )
        else:
            self.provider = MockLLM()
        self.retries = retries

    def generate(self, prompt: str, output_type: type[T]) -> T:
        """Generate typed data, retrying invalid JSON/schema responses."""
        schema = output_type.model_json_schema()
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                raw = self.provider.generate(prompt, schema)
                if isinstance(raw, str):
                    raw = json.loads(raw)
                return output_type.model_validate(raw)
            except (ValueError, json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                logger.warning("Structured LLM validation attempt %s failed: %s", attempt + 1, exc)
                prompt = f"{prompt}\nReturn only data conforming to this schema: {json.dumps(schema)}"
        raise ValueError(f"Unable to obtain valid structured output: {last_error}") from last_error
