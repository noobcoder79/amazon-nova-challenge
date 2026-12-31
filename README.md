# Voice Escalation Copilot

Interviews a support agent with six questions, then drafts and routes the escalation ticket.

[![CI](https://github.com/noobcoder79/amazon-nova-challenge/actions/workflows/ci.yml/badge.svg)](https://github.com/noobcoder79/amazon-nova-challenge/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-4f46e5)](LICENSE)

## What it does

A support agent passes a difficult case to another team, and details get lost on the way. This Python package asks for them in a fixed order and writes a first draft of the ticket.

- **Interview.** Six short questions: the issue, the reference, the timeline, the impact, the urgency and the wanted result. An Amazon Nova Lite client can word the follow-up questions. Without one, or when it fails, the scripted questions are used.
- **Ticket draft.** A rule-based analyser turns the answers into category, desk, priority, escalation level, SLA and churn risk, next actions and a reply. It lists the words that led to each decision.

It started as an entry for the Amazon Nova hackathon.

## Try it

You need Python 3.10 or newer. No key is needed.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
cd backend
python -c "from app.services.rules import analyze_with_rules as draft; print(draft('The app crashed and they are furious.').model_dump_json(indent=2))"
```

## How it works

```mermaid
flowchart LR
  Q[Six questions] --> B[Case brief]
  B --> R[Rules in shared/rules.json]
  R --> D[Ticket draft with reasons]
```

- **The rules explain themselves.** The category, priority, sentiment and every raised flag list the words behind them. A default, such as medium priority, has none. Whole words count, so "happened" is not an app problem. "No legal threat" does not count as a legal threat, but "if this is not solved they will cancel" does count as a risk.
- **The place of an answer matters.** The category comes from the issue and the wanted result first, not from an invoice number in the reference. "Today" is a deadline only in the urgency answer.

## Tests

From `backend/`, with the virtual environment active:

```bash
python -m pytest
ruff check .
```

No test needs a network or a key. The 98 tests cover the 28 rule cases in `shared/cases.json`, the interview steps, and the Bedrock request with a fake answer.

After changing a rule, run `python -m tests.golden` in `backend/` and review the difference.

## Limits

- **Nova has not been tested against AWS in this version.** The tests use a fake client.
- **The rules only know English keywords.** They miss anything they have no word for, and they can misread a sentence. A person should check every draft.
- **There is no speech-to-speech model.** The hackathon version had a Nova Sonic module. It sent the typed answers as text together with silent audio, its output never changed the ticket, and it was removed.
- **It is a package, not an app.** There is no server and no interface here.

## Credits and licence

Built with [Pydantic](https://pydantic.dev), MIT licensed. Amazon Nova and Amazon Bedrock are services of Amazon Web Services. This project is not connected to or endorsed by Amazon.

The example cases are invented.

[MIT](LICENSE), copyright 2026 [noobcoder](https://github.com/noobcoder79).
