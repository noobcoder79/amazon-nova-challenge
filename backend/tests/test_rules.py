from __future__ import annotations

import json

import pytest

from app.schemas import TicketCategory
from app.services.rules import RULES, analyze_with_rules
from app.services.text import shorten

from .golden import GOLDEN, load, results, transcript_of

CASES = load("cases.json")


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_expected_decision(case):
    draft = analyze_with_rules(transcript_of(case)).draft.model_dump(mode="json")
    assert {key: draft[key] for key in case["expect"]} == case["expect"]


def test_golden_file_is_current():
    assert json.loads(GOLDEN.read_text(encoding="utf-8")) == results(), "Run: python -m tests.golden"


def test_every_category_has_a_desk_and_texts():
    values = {category.value for category in TicketCategory}
    for table in ("desks", "title_prefix", "next_actions"):
        assert set(RULES[table]) == values
    assert values <= set(RULES["resolution_path"])


def test_the_reason_names_the_matched_words():
    result = analyze_with_rules("The app crashed and they are furious, it is urgent.")
    reasons = {signal.field: signal.matched for signal in result.signals}
    assert reasons == {
        "category": ["crashed", "app"],
        "priority": ["urgent"],
        "sentiment": ["furious"],
        "churn_risk": ["furious"],
    }


def test_no_made_up_impact_or_confidence():
    result = analyze_with_rules("The invoice number is missing on the PDF.")
    assert result.confidence is None
    assert result.draft.customer_impact.startswith("Not stated")


def test_warnings():
    assert "No known keyword" in analyze_with_rules("Something is odd here.").warnings[0]
    assert "only reads English" in analyze_with_rules("ग्राहक को दो बार पैसे कटने की शिकायत है।").warnings[0]


def test_longest_allowed_text_gives_a_valid_draft():
    draft = analyze_with_rules("app " * 2000).draft
    assert len(draft.title) <= 120
    assert len(draft.summary) <= 600


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        ("short  text\n", 20, "short text"),
        ("one two three four", 12, "one two…"),
        ("abcdefghijkl", 6, "abcde…"),
        ("exactly ten", 11, "exactly ten"),
    ],
)
def test_shorten(text, limit, expected):
    assert shorten(text, limit) == expected
    assert len(shorten(text, limit)) <= limit


@pytest.mark.parametrize("name", results())
def test_every_raised_flag_has_a_reason(name):
    result = results()[name]["result"]
    draft, fields = result["draft"], {signal["field"] for signal in result["signals"]}
    raised = {
        "category": draft["category"] != "other",
        "priority": draft["priority"] != "medium",
        "sentiment": draft["sentiment"] != "neutral",
        "sla_risk": draft["sla_risk"] == "high",
        "churn_risk": draft["churn_risk"] != "low",
        "requires_manager_review": draft["requires_manager_review"],
        "refund_requested": draft["refund_requested"],
    }
    assert fields == {field for field, is_raised in raised.items() if is_raised}
