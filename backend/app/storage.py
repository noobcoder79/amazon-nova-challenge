from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from .schemas import CreateTicketRequest, TicketCounts, TicketListResponse, TicketRecord, TicketStatus

log = logging.getLogger(__name__)


def _now() -> str:
    # timezone.utc and not datetime.UTC, which needs Python 3.11.
    return datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: UP017


class TicketStore:
    """Tickets in one JSON file, newest first. Meant for one server process."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()

    def _read(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except ValueError:
            data = None
        if isinstance(data, list):
            return data

        # Never write over a file that cannot be read: put it aside, so the tickets can be rescued.
        aside = self.path.with_name(f"{self.path.stem}.unreadable-{uuid4().hex[:8]}{self.path.suffix}")
        os.replace(self.path, aside)
        log.error("The ticket file was unreadable. It was moved to %s and a new one is used.", aside)
        return []

    def _write(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def create(self, payload: CreateTicketRequest) -> TicketRecord:
        ticket = TicketRecord(
            id=f"TKT-{uuid4().hex[:8].upper()}",
            created_at=_now(),
            transcript=payload.transcript,
            draft=payload.draft,
        )
        with self.lock:
            self._write([ticket.model_dump(mode="json"), *self._read()])
        return ticket

    def set_status(self, ticket_id: str, status: TicketStatus) -> TicketRecord | None:
        with self.lock:
            items = self._read()
            for item in items:
                if isinstance(item, dict) and item.get("id") == ticket_id:
                    try:
                        ticket = TicketRecord.model_validate({**item, "status": status})
                    except ValidationError:
                        return None  # A damaged record is not in the list either.
                    item["status"] = status
                    self._write(items)
                    return ticket
        return None

    def recent(self, limit: int = 20) -> TicketListResponse:
        """Open tickets first, then resolved ones, each newest first. The counts cover all of them."""
        with self.lock:
            items = self._read()

        tickets: list[TicketRecord] = []
        for item in items:
            try:
                tickets.append(TicketRecord.model_validate(item))
            except ValidationError:
                # One bad record must not hide the others. It stays in the file.
                log.warning("Skipped a ticket that does not fit the schema")

        waiting = [t for t in tickets if t.status == "open"]
        counts = TicketCounts(
            open=len(waiting),
            resolved=len(tickets) - len(waiting),
            manager_review=sum(t.draft.requires_manager_review for t in waiting),
            critical=sum(t.draft.priority == "critical" for t in waiting),
            sla_high=sum(t.draft.sla_risk == "high" for t in waiting),
        )
        tickets.sort(key=lambda t: t.status != "open")  # Stable, so the newest stay first.
        return TicketListResponse(items=tickets[:limit], counts=counts)
