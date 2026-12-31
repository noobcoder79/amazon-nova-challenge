"""The rule-based analyser: keywords in, ticket draft out, with the matched words as the reason.

The words and texts are in shared/rules.json. Every implementation of the rules must give the results
in shared/golden.json for the cases in shared/cases.json.
"""

from __future__ import annotations

import json
import re
from functools import cache

from ..config import SHARED_DIR
from ..schemas import AnalyzeResponse, Signal, TicketDraft
from .intake_service import STEPS
from .text import SPACE, as_sentence, collapse, shorten

RULES = json.loads((SHARED_DIR / "rules.json").read_text(encoding="utf-8"))
NOT_PROVIDED = "not provided."

_CLAUSE_END = re.compile(r"[.!?;:,\n]|(?<![a-z0-9])but(?![a-z0-9])")
_SPACES = re.compile(SPACE)
_LATIN = re.compile(r"[a-z]")
_OTHER_SCRIPT = re.compile(r"[\u0370-\u1fff\u3040-\ud7ff]")


@cache
def _pattern(phrase: str) -> re.Pattern[str]:
    """`refund*` also matches refunds and refunded. Without a star only the whole word matches."""
    words = [re.escape(w.rstrip("*")) + ("[a-z]*" if w.endswith("*") else "") for w in phrase.split(" ")]
    return re.compile(r"(?<![a-z0-9])" + SPACE.join(words) + r"(?![a-z0-9])")


def _is_negated(text: str, start: int) -> bool:
    """True for "no legal threat", false for "if this is not solved they will cancel"."""
    words = [w for w in _SPACES.split(_CLAUSE_END.split(text[:start])[-1]) if w]
    if any(w in RULES["condition_words"] for w in words):
        return False
    return any(w in RULES["negation_words"] for w in words[-3:])


def _find(phrases: list[str], text: str, *, negation: bool = True) -> list[str]:
    found: list[str] = []
    for phrase in phrases:
        for match in _pattern(phrase).finditer(text):
            word = collapse(match.group())
            if word not in found and not (negation and _is_negated(text, match.start())):
                found.append(word)
    return found


def _read_sections(transcript: str) -> dict[str, str]:
    """Split a brief from the interview into its answers. Free text gives an empty dict."""
    sections: dict[str, str] = {}
    current = ""
    for line in transcript.split("\n"):
        step = next((s for s in STEPS if line.startswith(s.brief_label + ":")), None)
        if step:
            current = step.key
            line = line[len(step.brief_label) + 1 :]
        sections[current] = collapse(sections.get(current, "") + " " + line)
    known = {key: text for key, text in sections.items() if text and text.lower() != NOT_PROVIDED}
    return known if "issue_summary" in known else {}


def _normalise(text: str) -> str:
    text = text.lower().replace("\u2019", "'")
    for phrase in RULES["ignore_phrases"]:
        text = _pattern(phrase).sub(" ", text)
    return text


def _pick_category(text: str) -> tuple[str, list[str]]:
    for rule in RULES["category"]:
        if found := _find(rule["words"], text, negation=False):
            return rule["value"], found
    return "other", []


def analyze_with_rules(transcript: str) -> AnalyzeResponse:
    sections = _read_sections(transcript)
    body = "\n".join(sections.values()) if sections else transcript
    text = _normalise(body)
    signals: list[Signal] = []

    def note(field: str, value: str, matched: list[str]) -> None:
        if matched:
            signals.append(Signal(field=field, value=value, matched=matched))

    # What the customer reports and wants says more about the category than, say, an invoice number.
    core = _normalise("\n".join(sections.get(key, "") for key in ("issue_summary", "desired_resolution")))
    category, matched = _pick_category(core)
    if not matched:
        category, matched = _pick_category(text)
    note("category", category, matched)

    priority, matched_priority = "medium", []
    for level in ("critical", "high", "low"):
        if matched := _find(RULES["priority"][level], text, negation=level != "low"):
            priority, matched_priority = level, matched
            note("priority", level, matched)
            break

    sentiment, matched_sentiment = "neutral", []
    for tone in ("negative", "positive"):
        if matched := _find(RULES["sentiment"][tone], text):
            sentiment, matched_sentiment = tone, matched
            note("sentiment", tone, matched)
            break

    # "Not refunded yet" is still about a refund. Refusals such as "not want a refund" are ignore_phrases.
    duplicate_charge = _find(RULES["duplicate_charge"], text)
    refund_words = _find(RULES["refund"], text, negation=False) + duplicate_charge
    note("refund_requested", "yes", refund_words)
    refund_requested = bool(refund_words)

    # A critical priority also needs a manager and is urgent. Then the same words are the reason.
    critical_words = matched_priority if priority == "critical" else []
    manager_words = _find(RULES["manager_review"], text) or critical_words
    note("requires_manager_review", "yes", manager_words)
    manager_review = bool(manager_words)

    if priority == "critical":
        escalation = "incident"
    elif priority == "high" and category in ("technical", "account"):
        escalation = "specialist"
    elif priority == "high" or manager_review:
        escalation = "supervisor"
    else:
        escalation = "none"

    # "Today" is a deadline in the urgency answer, but only a date in the timeline answer.
    deadline_text = _normalise(sections.get("urgency", "")) if sections else text
    deadline_words = _find(RULES["sla_high"], deadline_text) or critical_words
    note("sla_risk", "high", deadline_words)
    if deadline_words:
        sla_risk = "high"
    else:
        sla_risk = "low" if priority == "low" else "medium"

    churn_risk = "low"
    for level in ("high", "medium"):
        if matched := _find(RULES["churn"][level], text):
            churn_risk = level
            note("churn_risk", level, matched)
            break
    if churn_risk == "low" and sentiment == "negative":
        churn_risk = "medium"
        note("churn_risk", "medium", matched_sentiment)

    if escalation == "incident":
        path = "incident"
    elif duplicate_charge:
        path = "duplicate_charge"
    else:
        path = "refund" if refund_requested else category

    texts = RULES["text"]
    desk = RULES["desks"][category]
    actions = [texts["send_to"].replace("{desk}", desk), *RULES["next_actions"][category]]
    if manager_review:
        actions.append(texts["manager_action"])

    warnings = []
    if len(_OTHER_SCRIPT.findall(text)) > len(_LATIN.findall(text)):
        warnings.append(RULES["warnings"]["not_english"])
    elif category == "other":
        warnings.append(RULES["warnings"]["no_match"].replace("{desk}", desk))

    impact = sections.get("customer_impact", "")
    draft = TicketDraft(
        title=f"{RULES['title_prefix'][category]}: {shorten(sections.get('issue_summary', body), 80)}",
        summary=_summary(sections, transcript),
        category=category,
        priority=priority,
        sentiment=sentiment,
        route_to=desk,
        escalation_level=escalation,
        sla_risk=sla_risk,
        churn_risk=churn_risk,
        requires_manager_review=manager_review,
        refund_requested=refund_requested,
        customer_impact=_impact(impact),
        resolution_path=RULES["resolution_path"][path],
        next_actions=actions,
        suggested_reply=texts["reply"].replace("{desk}", desk),
    )
    return AnalyzeResponse(draft=draft, source="rules", signals=signals, warnings=warnings)


def _impact(answer: str) -> str:
    if not answer:
        return RULES["text"]["impact_missing"]
    # The field needs 5 characters, so "No." gets a few words around it.
    return shorten(answer, 500) if len(answer) >= 5 else RULES["text"]["impact_short"].replace("{answer}", answer)


def _summary(sections: dict[str, str], transcript: str) -> str:
    if not sections:
        return shorten(transcript, 600)
    parts = [as_sentence(sections["issue_summary"])]
    for key, label in (("customer_impact", "Impact"), ("urgency", "Urgency"), ("desired_resolution", "Wants")):
        if key in sections:
            parts.append(f"{label}: {as_sentence(sections[key])}")
    summary = shorten(" ".join(parts), 1200)
    # A summary needs 10 characters. An answer like "Bug" alone is too short, so show the whole brief.
    return summary if len(summary) >= 10 else shorten(transcript, 600)
