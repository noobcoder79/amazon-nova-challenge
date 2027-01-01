from __future__ import annotations

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .config import REPO_DIR, Settings, load_settings
from .schemas import (
    AnalyzeResponse,
    CreateTicketRequest,
    IntakeNextRequest,
    IntakeNextResponse,
    StatusResponse,
    TicketListResponse,
    TicketRecord,
    TranscriptAnalyzeRequest,
    UpdateTicketRequest,
)
from .services.bedrock_lite_client import BedrockLiteClient, LanguageModel
from .services.intake_service import IntakeService
from .services.ticket_analyzer import TicketAnalyzer
from .storage import TicketStore


def create_app(settings: Settings | None = None, llm: LanguageModel | None = None) -> FastAPI:
    """Tests pass their own settings and a fake model. Then .env is never read."""
    if settings is None:
        load_dotenv(REPO_DIR / ".env")
        settings = load_settings()
    if llm is None:
        llm = BedrockLiteClient(settings.bedrock_api_key, settings.region, settings.bedrock_model_id)

    analyzer = TicketAnalyzer(llm)
    intake = IntakeService(llm)
    store = TicketStore(settings.tickets_file)

    app = FastAPI(
        title="Voice Escalation Copilot API",
        version="1.0.0",
        description="Turns a six-question interview into a routed escalation ticket.",
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type"],
        )

    @app.get("/api/status")
    def status() -> StatusResponse:
        live = llm.is_configured()
        return StatusResponse(analyzer="nova" if live else "rules", model=settings.bedrock_model_id if live else None)

    @app.post("/api/intake/next")
    def next_intake_step(payload: IntakeNextRequest) -> IntakeNextResponse:
        """Send all answers so far. Returns the next question, or the case brief when nothing is missing."""
        return intake.next_step(payload)

    @app.post("/api/analyze")
    def analyze(payload: TranscriptAnalyzeRequest) -> AnalyzeResponse:
        return analyzer.analyze(payload)

    @app.post("/api/tickets", status_code=201)
    def create_ticket(payload: CreateTicketRequest) -> TicketRecord:
        return store.create(payload)

    @app.get("/api/tickets")
    def list_tickets(limit: int = Query(default=20, ge=1, le=100)) -> TicketListResponse:
        return store.recent(limit)

    @app.patch("/api/tickets/{ticket_id}")
    def update_ticket(ticket_id: str, payload: UpdateTicketRequest) -> TicketRecord:
        ticket = store.set_status(ticket_id, payload.status)
        if ticket is None:
            raise HTTPException(status_code=404, detail="There is no ticket with this number.")
        return ticket

    return app
