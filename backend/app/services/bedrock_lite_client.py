from __future__ import annotations

import json
from typing import Any, Protocol
from urllib.parse import quote

import requests


class LanguageModel(Protocol):
    def is_configured(self) -> bool: ...

    def converse(self, prompt: str, max_tokens: int = 900, temperature: float = 0.2) -> str: ...


class BedrockError(RuntimeError):
    pass


class BedrockLiteClient:
    """Calls the Bedrock Converse API with a Bedrock API key (a bearer token)."""

    def __init__(self, api_key: str, region: str, model_id: str, timeout: float = 30) -> None:
        self.api_key = api_key
        self.region = region
        self.model_id = model_id
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def converse(self, prompt: str, max_tokens: int = 900, temperature: float = 0.2) -> str:
        if not self.api_key:
            raise BedrockError("No Bedrock API key is set")

        response = requests.post(
            f"https://bedrock-runtime.{self.region}.amazonaws.com/model/{quote(self.model_id, safe=':')}/converse",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "messages": [{"role": "user", "content": [{"text": prompt}]}],
                "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature},
            },
            timeout=self.timeout,
        )
        if response.status_code != 200:
            raise BedrockError(f"Bedrock answered {response.status_code}: {response.text[:300]}")

        blocks = response.json()["output"]["message"]["content"]
        text = "".join(block.get("text", "") for block in blocks)
        if not text:
            raise BedrockError("Bedrock answered without text")
        return text


def extract_json(text: str) -> dict[str, Any]:
    """Models sometimes wrap JSON in a code fence or a sentence. Take the first object that can be read."""
    start = text.find("{")
    while start != -1:
        try:
            value, _ = json.JSONDecoder().raw_decode(text, start)
        except ValueError:
            value = None
        if value:
            return value
        start = text.find("{", start + 1)
    raise ValueError("The model's answer has no JSON object")
