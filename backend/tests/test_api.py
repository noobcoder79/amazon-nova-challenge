from __future__ import annotations

import json

import pytest

from app.config import load_settings
from app.services.rules import analyze_with_rules

from .conftest import FakeModel

TEXT = "The customer was charged twice and is angry."


def test_from_interview_to_resolved_ticket_without_a_key(make_client):
    client = make_client()
    assert client.get("/api/status").json() == {"analyzer": "rules", "model": None}

    answers = []
    while not (step := client.post("/api/intake/next", json={"answers": answers}).json())["is_complete"]:
        assert step["next_question"]["source"] == "script"
        answers.append({"key": step["next_question"]["key"], "answer": "The parcel never arrived"})

    analysis = client.post("/api/analyze", json={"transcript": step["transcript"]}).json()
    assert analysis["source"] == "rules"
    assert analysis["draft"]["route_to"] == "Logistics Desk"

    created = client.post("/api/tickets", json={"transcript": step["transcript"], "draft": analysis["draft"]})
    assert created.status_code == 201
    ticket_id = created.json()["id"]

    assert client.patch(f"/api/tickets/{ticket_id}", json={"status": "resolved"}).json()["status"] == "resolved"
    listed = client.get("/api/tickets").json()
    assert [t["id"] for t in listed["items"]] == [ticket_id]
    assert listed["counts"]["open"] == 0


def test_nova_draft_is_tidied_and_checked(make_client, nova_draft):
    model = FakeModel("Here you are:\n" + json.dumps(nova_draft))
    client = make_client(model)
    assert client.get("/api/status").json()["analyzer"] == "nova"
    body = client.post("/api/analyze", json={"transcript": TEXT}).json()
    assert body["source"] == "nova"
    assert body["confidence"] == 0.9
    assert body["draft"]["category"] == "refund"
    assert body["draft"]["priority"] == "high"
    assert len(body["draft"]["next_actions"]) == 6
    assert body["warnings"] == []
    assert TEXT in model.prompts[0]


def test_nova_cannot_invent_a_desk(make_client, nova_draft):
    body = (
        make_client(FakeModel(nova_draft | {"route_to": "Moon Base"}))
        .post("/api/analyze", json={"transcript": TEXT})
        .json()
    )
    assert body["draft"]["route_to"] == "Refund Desk"
    assert "Moon Base" in body["warnings"][0]


@pytest.mark.parametrize("value", [None, "high", 7, True])
def test_a_strange_confidence_becomes_null(make_client, nova_draft, value):
    client = make_client(FakeModel(nova_draft | {"confidence": value}))
    assert client.post("/api/analyze", json={"transcript": TEXT}).json()["confidence"] is None


@pytest.mark.parametrize(
    "answer", [RuntimeError("secret-detail from AWS"), "sorry", "{broken}", {"title": "Only a title"}]
)
def test_the_rules_take_over_when_nova_fails(make_client, answer):
    response = make_client(FakeModel(answer)).post("/api/analyze", json={"transcript": TEXT})
    body = response.json()
    assert body["source"] == "rules"
    assert body["draft"] == analyze_with_rules(TEXT).draft.model_dump(mode="json")
    assert "rule-based" in body["warnings"][0]
    assert "secret-detail" not in response.text


def test_bad_input_is_refused(make_client):
    client = make_client()
    draft = analyze_with_rules(TEXT).draft.model_dump(mode="json")
    assert client.post("/api/analyze", json={"transcript": "short"}).status_code == 422
    assert client.post("/api/analyze", json={"transcript": "x" * 8001}).status_code == 422
    assert client.post("/api/tickets", json={"transcript": TEXT, "draft": draft | {"title": ""}}).status_code == 422
    assert client.patch("/api/tickets/TKT-NOPE", json={"status": "resolved"}).status_code == 404
    assert client.patch("/api/tickets/TKT-NOPE", json={"status": "deleted"}).status_code == 422
    assert client.get("/api/tickets?limit=0").status_code == 422


def test_other_websites_may_not_read_the_api(make_client):
    response = make_client().get("/api/tickets", headers={"Origin": "https://example.com"})
    assert "access-control-allow-origin" not in response.headers


def test_settings_from_the_environment(monkeypatch):
    names = (
        "AWS_REGION",
        "BEDROCK_MODEL_ID",
        "AWS_BEARER_TOKEN_BEDROCK",
        "AWS_BEDROCK_KEY",
        "CORS_ORIGINS",
        "TICKETS_FILE",
    )
    for name in names:
        monkeypatch.setenv(name, "")  # as in an unedited copy of .env.example
    settings = load_settings()
    assert settings.region == "us-east-1"
    assert settings.bedrock_model_id == "amazon.nova-lite-v1:0"
    assert settings.bedrock_api_key == ""
    assert settings.cors_origins == ()
    assert settings.tickets_file.name == "tickets.json"

    monkeypatch.setenv("AWS_BEDROCK_KEY", "old-name")
    assert load_settings().bedrock_api_key == "old-name"
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "new-name")
    assert load_settings().bedrock_api_key == "new-name"


def test_text_that_is_mostly_spaces_is_refused(make_client):
    client = make_client()
    assert client.post("/api/analyze", json={"transcript": "   Help   \n\n"}).status_code == 422
    assert client.post("/api/analyze", json={"transcript": "Issue summary: Bug"}).status_code == 200


def test_desk_names_from_nova_may_differ_in_case_and_spaces(make_client, nova_draft):
    client = make_client(FakeModel(nova_draft | {"route_to": " refund desk "}))
    body = client.post("/api/analyze", json={"transcript": TEXT}).json()
    assert (body["source"], body["draft"]["route_to"], body["warnings"]) == ("nova", "Refund Desk", [])


@pytest.mark.parametrize("desk", ["Moon Base", "M", " ".join(["Very Long Desk"] * 6), 7, None])
def test_an_unknown_desk_is_replaced_everywhere(make_client, nova_draft, desk):
    answer = nova_draft | {
        "route_to": desk,
        "suggested_reply": f"The {desk} team will call you.",
        "next_actions": [f"Send to {desk}"],
    }
    body = make_client(FakeModel(answer)).post("/api/analyze", json={"transcript": TEXT}).json()
    assert body["source"] == "nova"
    assert body["draft"]["route_to"] == "Refund Desk"
    assert len(body["warnings"]) == 1
    if isinstance(desk, str) and len(desk) > 3:
        assert body["draft"]["suggested_reply"] == "The Refund Desk team will call you."
        assert body["draft"]["next_actions"] == ["Send to Refund Desk"]


@pytest.mark.parametrize("desk", ["refund", "Refund", "refund request", "Payment"])
def test_an_ordinary_word_as_desk_does_not_change_the_reply(make_client, nova_draft, desk):
    reply = "Your refund request is with us. Payment takes five days."
    answer = nova_draft | {"route_to": desk, "suggested_reply": reply, "next_actions": ["Check the refund request"]}
    body = make_client(FakeModel(answer)).post("/api/analyze", json={"transcript": TEXT}).json()
    assert body["source"] == "nova"
    assert body["draft"]["route_to"] == "Refund Desk"
    assert body["draft"]["suggested_reply"] == reply
    assert body["draft"]["next_actions"] == ["Check the refund request"]
    assert "check the reply" in body["warnings"][0]


def test_nova_has_room_for_a_hindi_draft(make_client, nova_draft):
    model = FakeModel(nova_draft)
    make_client(model).post("/api/analyze", json={"transcript": TEXT, "language": "hi"})
    assert model.token_limits[0] >= 2500


def test_blank_or_huge_ticket_texts_are_refused(make_client):
    client = make_client()
    draft = analyze_with_rules(TEXT).draft.model_dump(mode="json")

    def save(transcript=TEXT, **change):
        return client.post("/api/tickets", json={"transcript": transcript, "draft": draft | change}).status_code

    assert save(transcript=" " * 20) == 422
    assert save(title=" " * 20) == 422
    assert save(next_actions=["  "]) == 422
    assert save(next_actions=["x" * 301]) == 422
    assert save(next_actions=["x" * 300]) == 201


def test_blank_or_long_actions_from_nova_do_not_cost_the_draft(make_client, nova_draft):
    answer = nova_draft | {"next_actions": ["", "word " * 100, "Call back"]}
    body = make_client(FakeModel(answer)).post("/api/analyze", json={"transcript": TEXT}).json()
    assert body["source"] == "nova"
    assert len(body["draft"]["next_actions"]) == 2
