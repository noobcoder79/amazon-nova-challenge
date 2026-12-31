from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from .services.text import collapse

Language = Literal["en", "hi"]


class TicketCategory(str, Enum):
    billing = "billing"
    delivery = "delivery"
    technical = "technical"
    account = "account"
    refund = "refund"
    other = "other"


class TicketPriority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class EscalationLevel(str, Enum):
    none = "none"
    supervisor = "supervisor"
    specialist = "specialist"
    incident = "incident"


class RiskLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Sentiment(str, Enum):
    positive = "positive"
    neutral = "neutral"
    negative = "negative"


# Intake


class IntakeAnswer(BaseModel):
    key: str = Field(min_length=2, max_length=64)
    answer: str = Field(max_length=1000)


class IntakeQuestion(BaseModel):
    key: str
    label: str
    prompt: str = Field(min_length=5, max_length=300)
    help_text: str = Field(min_length=5, max_length=240)
    source: Literal["nova", "script"] = "script"


class IntakeNextRequest(BaseModel):
    answers: list[IntakeAnswer] = Field(default_factory=list, max_length=12)
    language: Language = "en"


class IntakeNextResponse(BaseModel):
    answers: list[IntakeAnswer]
    next_question: IntakeQuestion | None = None
    is_complete: bool
    transcript: str | None = None
    missing: list[str] = Field(default_factory=list)


# Analysis


def _spaces_do_not_count(value: str) -> str:
    if len(collapse(value)) < 10:
        raise ValueError("The text needs at least 10 characters, not counting extra spaces.")
    return value


Transcript = Annotated[str, Field(min_length=10, max_length=8000), AfterValidator(_spaces_do_not_count)]


class TranscriptAnalyzeRequest(BaseModel):
    transcript: Transcript
    language: Language = "en"


class TicketDraft(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=5, max_length=120)
    summary: str = Field(min_length=10, max_length=2000)
    category: TicketCategory
    priority: TicketPriority
    sentiment: Sentiment
    route_to: str = Field(min_length=3, max_length=64)
    escalation_level: EscalationLevel
    sla_risk: RiskLevel
    churn_risk: RiskLevel
    requires_manager_review: bool
    refund_requested: bool = False
    customer_impact: str = Field(min_length=5, max_length=500)
    resolution_path: str = Field(min_length=5, max_length=280)
    next_actions: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(default_factory=list, max_length=6)
    suggested_reply: str = Field(min_length=5, max_length=1200)


class Signal(BaseModel):
    """Why the rules chose a value: the words they matched."""

    field: str
    value: str
    matched: list[str]


class AnalyzeResponse(BaseModel):
    draft: TicketDraft
    source: Literal["nova", "rules"]
    # The model's own estimate, or null. The rules do not produce one.
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    signals: list[Signal] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# Tickets

TicketStatus = Literal["open", "resolved"]


class CreateTicketRequest(BaseModel):
    transcript: Transcript
    draft: TicketDraft


class UpdateTicketRequest(BaseModel):
    status: TicketStatus


class TicketRecord(BaseModel):
    id: str
    created_at: str
    status: TicketStatus = "open"
    transcript: str
    draft: TicketDraft


class TicketCounts(BaseModel):
    open: int = 0
    resolved: int = 0
    manager_review: int = 0
    critical: int = 0
    sla_high: int = 0


class TicketListResponse(BaseModel):
    items: list[TicketRecord]
    counts: TicketCounts


class StatusResponse(BaseModel):
    analyzer: Literal["nova", "rules"]
    model: str | None
