from __future__ import annotations

import json

import pytest
import requests
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings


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


@pytest.fixture
def make_client(tmp_path):
    def make(llm=None) -> TestClient:
        settings = Settings(tickets_file=tmp_path / "data" / "tickets.json")
        return TestClient(create_app(settings, llm or FakeModel(configured=False)))

    return make


@pytest.fixture
def nova_draft() -> dict:
    return {
        "title": "Duplicate charge on a harness order",
        "summary": "The customer was charged twice and wants one charge reversed.",
        "category": "Refund",
        "priority": "HIGH",
        "sentiment": "negative",
        "route_to": "Refund Desk",
        "escalation_level": "supervisor",
        "sla_risk": "high",
        "churn_risk": "medium",
        "requires_manager_review": True,
        "refund_requested": True,
        "customer_impact": "Money is blocked on the card.",
        "resolution_path": "Confirm the duplicate and refund it.",
        "next_actions": [f"Step {n}" for n in range(8)],
        "suggested_reply": "We are checking the second charge now.",
        "confidence": 0.9,
    }
