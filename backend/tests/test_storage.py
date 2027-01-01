from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.schemas import CreateTicketRequest
from app.services.rules import analyze_with_rules
from app.storage import TicketStore


def request_for(text: str) -> CreateTicketRequest:
    return CreateTicketRequest(transcript=text, draft=analyze_with_rules(text).draft)


@pytest.fixture
def store(tmp_path) -> TicketStore:
    return TicketStore(tmp_path / "new" / "folder" / "tickets.json")


def test_newest_first_and_kept_after_a_restart(store):
    assert store.recent().items == []
    first = store.create(request_for("The invoice is wrong."))
    second = store.create(request_for("The app crashed."))
    assert [t.id for t in TicketStore(store.path).recent().items] == [second.id, first.id]
    assert first.id != second.id
    assert first.created_at.endswith("+00:00")


def test_counts_cover_all_open_tickets_not_only_the_page(store):
    outage = store.create(request_for("A full outage, legal action was mentioned."))
    for _ in range(3):
        store.create(request_for("The invoice is wrong."))
    page = store.recent(limit=2)
    assert len(page.items) == 2
    assert page.counts.model_dump() == {"open": 4, "resolved": 0, "manager_review": 1, "critical": 1, "sla_high": 1}

    assert store.set_status(outage.id, "resolved").status == "resolved"
    assert store.recent(2).counts.model_dump() == {
        "open": 3,
        "resolved": 1,
        "manager_review": 0,
        "critical": 0,
        "sla_high": 0,
    }
    assert store.set_status(outage.id, "open").status == "open"


def test_unknown_ticket(store):
    assert store.set_status("TKT-NOPE", "resolved") is None


@pytest.mark.parametrize("content", [b"{ broken", b'{"not": "a list"}', b"\xff\xfe"])
def test_an_unreadable_file_is_kept_aside(store, content):
    store.path.parent.mkdir(parents=True)
    store.path.write_bytes(content)
    store.create(request_for("The invoice is wrong."))
    assert len(store.recent().items) == 1
    [aside] = store.path.parent.glob("tickets.unreadable-*.json")
    assert aside.read_bytes() == content


def test_one_bad_record_does_not_hide_or_delete_anything(store):
    good = store.create(request_for("The invoice is wrong."))
    items = [{"id": "TKT-OLD", "draft": {"priority": "???"}}, "text", *json.loads(store.path.read_text())]
    store.path.write_text(json.dumps(items))
    assert [t.id for t in store.recent().items] == [good.id]
    store.create(request_for("The app crashed."))
    assert len(json.loads(store.path.read_text())) == 4


def test_parallel_writes_lose_nothing(store):
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda n: store.create(request_for(f"Invoice number {n} is wrong.")), range(20)))
    assert store.recent(100).counts.open == 20


def test_a_damaged_record_cannot_be_changed(store):
    store.create(request_for("The invoice is wrong."))
    items = [{"id": "TKT-OLD", "draft": {}}, *json.loads(store.path.read_text(encoding="utf-8"))]
    store.path.write_text(json.dumps(items), encoding="utf-8")
    assert store.set_status("TKT-OLD", "resolved") is None


def test_open_tickets_are_not_hidden_behind_resolved_ones(store):
    oldest = store.create(request_for("The invoice is wrong."))
    for _ in range(3):
        store.set_status(store.create(request_for("The app crashed.")).id, "resolved")
    page = store.recent(limit=2)
    assert page.items[0].id == oldest.id
    assert page.counts.open == 1
    assert page.counts.resolved == 3
