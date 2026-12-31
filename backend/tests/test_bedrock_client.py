from __future__ import annotations

import pytest
import requests

from app.services.bedrock_lite_client import BedrockError, BedrockLiteClient, extract_json


class FakeResponse:
    def __init__(self, status_code: int, body: dict) -> None:
        self.status_code = status_code
        self.body = body
        self.text = str(body)

    def json(self) -> dict:
        return self.body


def reply(*blocks: dict) -> dict:
    return {"output": {"message": {"content": list(blocks)}}}


@pytest.fixture
def calls(monkeypatch):
    seen: list[dict] = []
    seen_response = {"value": FakeResponse(200, reply({"text": "Hello"}))}

    def post(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return seen_response["value"]

    monkeypatch.setattr(requests, "post", post)
    return seen, seen_response


def test_sends_the_converse_request(calls):
    seen, _ = calls
    client = BedrockLiteClient("test-key", "eu-west-1", "amazon.nova-lite-v1:0")
    assert client.converse("Hi", max_tokens=50) == "Hello"
    [call] = seen
    assert call["url"] == "https://bedrock-runtime.eu-west-1.amazonaws.com/model/amazon.nova-lite-v1:0/converse"
    assert call["headers"]["Authorization"] == "Bearer test-key"
    assert call["json"]["messages"] == [{"role": "user", "content": [{"text": "Hi"}]}]
    assert call["json"]["inferenceConfig"]["maxTokens"] == 50
    assert call["timeout"]


def test_a_model_arn_is_escaped(calls):
    seen, _ = calls
    BedrockLiteClient("k", "us-east-1", "arn:aws:bedrock:us-east-1:0:inference-profile/x").converse("Hi")
    assert seen[0]["url"].endswith("inference-profile%2Fx/converse")


@pytest.mark.parametrize("response", [FakeResponse(403, {"message": "denied"}), FakeResponse(200, reply())])
def test_errors(calls, response):
    calls[1]["value"] = response
    with pytest.raises(BedrockError):
        BedrockLiteClient("test-key", "us-east-1", "m").converse("Hi")


def test_no_key_means_no_request(calls):
    client = BedrockLiteClient("", "us-east-1", "m")
    assert not client.is_configured()
    with pytest.raises(BedrockError):
        client.converse("Hi")
    assert calls[0] == []


def test_extract_json():
    assert extract_json('```json\n{"a": {"b": 1}}\n```') == {"a": {"b": 1}}
    assert extract_json('Shape {prompt, help_text}: {"a": 1} (as in {prompt})') == {"a": 1}
    for bad in ("", "no object", "} {"):
        with pytest.raises(ValueError):
            extract_json(bad)
