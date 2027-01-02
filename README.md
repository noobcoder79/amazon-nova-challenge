# Voice Escalation Copilot

Interviews a support agent with six questions, then drafts and routes the escalation ticket.

[![CI](https://github.com/noobcoder79/amazon-nova-challenge/actions/workflows/ci.yml/badge.svg)](https://github.com/noobcoder79/amazon-nova-challenge/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-4f46e5)](LICENSE)

## What it does

A support agent passes a difficult case to another team, and details get lost on the way. This API asks for them in a fixed order and turns the answers into a ticket.

- **Interview.** Six short questions: the issue, the reference, the timeline, the impact, the urgency and the wanted result.
- **Ticket.** The answers become a draft with category, desk, priority, escalation level, SLA and churn risk, next actions and a reply to the customer.
- **Queue.** Approved tickets are listed with counts for open, critical and manager review cases. They can be resolved and reopened.

With an Amazon Bedrock key, Amazon Nova Lite words the follow-up questions and writes the draft. Without a key, a rule-based analyser does the job and shows which words led to each decision.

It started as an entry for the Amazon Nova hackathon.

## Try it

You need Python 3.10 or newer. No key is needed.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
python backend/main.py
```

Open http://127.0.0.1:8000/docs to try each request in the browser.

### With Amazon Nova

Copy `.env.example` to `.env`, put a Bedrock API key in `AWS_BEARER_TOKEN_BEDROCK`, and restart the API. Your account needs access to `amazon.nova-lite-v1:0`, or name another model in `BEDROCK_MODEL_ID`. AWS charges for each request, and the answers are sent to AWS.

## How it works

- **One set of rules, two languages.** Questions, keywords and texts are in `shared/`. The Python analyser and the TypeScript library in `frontend/src/lib` read the same files. Both are tested against `shared/golden.json`, so they must give the same draft, word for word.

```mermaid
flowchart LR
  C[Client] --> API[FastAPI]
  API --> N{Bedrock key?}
  N -->|yes| NL[Amazon Nova Lite]
  N -->|no| R[Rules in Python]
  NL -->|error or invalid answer| R
  API --> F[(tickets.json)]
```

- **The rules explain themselves.** The category, priority, sentiment and every raised flag list the words behind them. A default, such as medium priority, has none. Whole words count, so "happened" is not an app problem. "No legal threat" does not count as a legal threat, but "if this is not solved they will cancel" does count as a risk.
- **The place of an answer matters.** The category comes from the issue and the wanted result first, not from an invoice number in the reference. "Today" is a deadline only in the urgency answer.
- **The model is checked.** Nova's answer must fit the ticket schema. If the call fails or the answer does not fit, the rules write the draft and the response says so. If Nova names a desk that does not exist, the desk of the category is used, with a warning. AWS error details stay in the server log.
- **Nothing gets lost.** The client sends all answers each time and the API keeps no session. A ticket file that cannot be read is put aside, not overwritten.

## Tests

```bash
# API and rules, from backend/ with the virtual environment active
pip install -r requirements-dev.txt
python -m pytest
ruff check .

# TypeScript library, from frontend/
npm install
npm test
npm run lint
```

The TypeScript library needs Node 22.22.2 or a later 22, 24.15 or a later 24, or 26 and newer.

No test needs a network or a key.

- **136 Python tests** cover the 28 rule cases in `shared/cases.json`, the interview steps, the ticket file (damaged files, parallel writes), the Bedrock request, and the API with a fake Bedrock client.
- **63 TypeScript tests** cover the same 28 rule cases against the same expected results, the interview steps, tickets in local storage, and API errors.

After changing a rule, run `python -m tests.golden` in `backend/` and review the difference.

## Limits

- **There is no interface.** `frontend/` holds the logic for a browser and its tests.
- **Nova has not been tested against AWS in this version.** The tests use a fake client.
- **The rules only know English keywords.** They miss anything they have no word for, and they can misread a sentence. A person should check every draft.
- **There is no speech-to-speech model.** The hackathon version had a Nova Sonic module. It sent the typed answers as text together with silent audio, its output never changed the ticket, and it was removed.
- **The ticket goes nowhere else.** Desk names are examples and there is no connection to a real help desk.
- **It is made for one computer.** There is no sign-in and tickets are saved unencrypted in one JSON file. Do not put the API on a public address.

## Credits and licence

Built with [FastAPI](https://fastapi.tiangolo.com), [Pydantic](https://pydantic.dev) and [Vite](https://vite.dev), all MIT licensed. Amazon Nova and Amazon Bedrock are services of Amazon Web Services. This project is not connected to or endorsed by Amazon.

The example cases are invented.

[MIT](LICENSE), copyright 2026 [noobcoder](https://github.com/noobcoder79).
