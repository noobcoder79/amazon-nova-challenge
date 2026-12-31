"""Full results for shared/cases.json. Run `python -m tests.golden` in backend/ after a rule change.

Every implementation of the rules is tested against this file, so all must give the same draft, word for word.
"""

from __future__ import annotations

import json

from app.config import SHARED_DIR
from app.services.intake_service import build_brief
from app.services.rules import analyze_with_rules

GOLDEN = SHARED_DIR / "golden.json"


def load(name: str) -> list[dict]:
    return json.loads((SHARED_DIR / name).read_text(encoding="utf-8"))


SAMPLES = {sample["id"]: sample["answers"] for sample in load("samples.json")}


def transcript_of(case: dict) -> str:
    return build_brief(SAMPLES[case["sample"]]) if "sample" in case else case["transcript"]


def results() -> dict[str, dict]:
    out = {}
    for case in load("cases.json"):
        transcript = transcript_of(case)
        out[case["name"]] = {
            "transcript": transcript,
            "result": analyze_with_rules(transcript).model_dump(mode="json"),
        }
    return out


if __name__ == "__main__":
    text = json.dumps(results(), indent=2, ensure_ascii=False) + "\n"
    GOLDEN.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {GOLDEN.name}")
