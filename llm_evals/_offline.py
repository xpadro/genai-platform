"""Offline doubles for `python -m llm_evals generate ... --fake` (no API spend).

They exist to exercise the WIRING, not to measure a model: the numbers of a fake run are
meaningless by design. Both satisfy llm_client.LLMClient structurally (.complete(), .model,
.fallback_model).
"""

from __future__ import annotations

import json

from llm_client import LLMResult


def minimal_response(schema: dict):
    """The simplest value that fits a JSON schema: first enum value, "", False, 0, [] or an
    object with every property. Generic: the fake knows nothing about any task."""
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if isinstance(kind, list):  # e.g. ["string", "null"]
        kind = kind[0]
    if kind == "object":
        return {name: minimal_response(sub) for name, sub in schema.get("properties", {}).items()}
    return {"array": [], "boolean": False, "string": "", "integer": 0, "number": 0}.get(kind)


class FakeSUT:
    """Answers every case with the minimal response that fits the task's output schema."""

    model = "fake-sut"
    fallback_model = "fake-sut-fallback"

    def complete(self, system, messages, max_tokens: int = 1024, output_schema=None) -> LLMResult:
        text = json.dumps(minimal_response(output_schema or {}))
        return LLMResult(text=text, model=self.model, status="ok", input_tokens=0, output_tokens=0, cost_usd=0.0)


class FakeJudge:
    """Always answers 'VERDICT: correct', so the judge path runs offline."""

    model = "fake-judge"
    fallback_model = "fake-judge-fallback"

    def complete(self, system, messages, max_tokens: int = 1024, output_schema=None) -> LLMResult:
        return LLMResult(text="reasoning goes here.\nVERDICT: correct", model=self.model, status="ok")
