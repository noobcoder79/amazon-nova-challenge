from __future__ import annotations

import json

import pytest
import requests


class FakeModel:
    """Stands in for Bedrock: returns prepared answers in order, or raises them."""

    def __init__(self, *answers, configured: bool = True) -> None:
        self.answers = list(answers)
        self.configured = configured
        self.prompts: list[str] = []
        self.token_limits: list[int] = []

    def is_configured(self) -> bool:
        return self.configured

    def converse(self, prompt: str, max_tokens: int = 900, temperature: float = 0.2) -> str:
        self.prompts.append(prompt)
        self.token_limits.append(max_tokens)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("A test tried to use the network")

    monkeypatch.setattr(requests.Session, "request", refuse)
