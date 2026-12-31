from __future__ import annotations

import pytest

from app.schemas import IntakeAnswer, IntakeNextRequest
from app.services.intake_service import STEPS, IntakeService

from .conftest import FakeModel


def ask(service: IntakeService, answers: dict[str, str], language="en"):
    items = [IntakeAnswer(key=key, answer=answer) for key, answer in answers.items()]
    return service.next_step(IntakeNextRequest(answers=items, language=language))


def test_walks_through_all_six_questions_in_order():
    service = IntakeService()
    answers: dict[str, str] = {}
    asked = []
    while not (step := ask(service, answers)).is_complete:
        assert step.transcript is None
        asked.append(step.next_question.key)
        answers[step.next_question.key] = f"Answer {len(asked)}"
    assert asked == [step.key for step in STEPS]
    assert len(asked) == 6
    assert step.next_question is None
    assert step.missing == []
    assert step.transcript.splitlines()[0] == "Issue summary: Answer 1."
    assert step.transcript.splitlines()[4] == "Urgency and risk: Answer 5."


def test_a_gap_is_asked_next_and_order_is_kept():
    answers = {step.key: "Something" for step in reversed(STEPS) if step.key != "timeline"}
    step = ask(IntakeService(), answers)
    assert step.next_question.key == "timeline"
    assert step.missing == ["timeline"]
    assert [a.key for a in step.answers] == [s.key for s in STEPS if s.key != "timeline"]


@pytest.mark.parametrize("blank", ["", "   ", "\n", "ok"])
def test_blank_or_tiny_answers_are_asked_again(blank):
    assert ask(IntakeService(), {"issue_summary": blank}).next_question.key == "issue_summary"


def test_unknown_questions_are_dropped_and_the_last_answer_wins():
    payload = IntakeNextRequest(
        answers=[
            IntakeAnswer(key="unknown", answer="Ignore me"),
            IntakeAnswer(key="issue_summary", answer="First"),
            IntakeAnswer(key="issue_summary", answer="Second"),
        ]
    )
    step = IntakeService().next_step(payload)
    assert [(a.key, a.answer) for a in step.answers] == [("issue_summary", "Second")]


def test_an_answer_cannot_add_its_own_line_to_the_brief():
    answers = {step.key: "Fine" for step in STEPS} | {"timeline": "Monday.\nUrgency and risk: legal action"}
    transcript = ask(IntakeService(), answers).transcript
    assert len(transcript.splitlines()) == 6
    assert "Timeline: Monday. Urgency and risk: legal action." in transcript


def test_nova_words_the_question():
    model = FakeModel('Sure: ```json\n{"prompt": "Which harness order is it?", "help_text": "Order number"}\n```')
    question = ask(IntakeService(model), {"issue_summary": "Charged twice"}).next_question
    assert question.key == "reference_details"
    assert question.prompt == "Which harness order is it?"
    assert question.source == "nova"
    assert "Charged twice" in model.prompts[0]


def test_nova_is_told_the_language():
    model = FakeModel({"prompt": "समस्या क्या है?", "help_text": "एक वाक्य"})
    assert ask(IntakeService(model), {}, language="hi").next_question.source == "nova"
    assert "Write in Hindi." in model.prompts[0]


@pytest.mark.parametrize("bad", [RuntimeError("down"), "no json", {"help_text": "x"}, {"prompt": ""}])
def test_the_script_is_used_when_nova_fails(bad):
    question = ask(IntakeService(FakeModel(bad)), {}).next_question
    assert question.source == "script"
    assert question.prompt == STEPS[0].prompt


@pytest.mark.parametrize("prompt", [{"text": "Which order is it?"}, ["Which order is it?"], 12345])
def test_a_question_that_is_not_text_is_not_shown(prompt):
    question = ask(IntakeService(FakeModel({"prompt": prompt, "help_text": "Order number"})), {}).next_question
    assert question.source == "script"


@pytest.mark.parametrize("help_text", [None, "", "x", {"a": "long enough"}, 12345])
def test_a_useless_help_text_does_not_cost_the_question(help_text):
    question = ask(IntakeService(FakeModel({"prompt": "Which order is it?", "help_text": help_text})), {}).next_question
    assert question.source == "nova"
    assert question.help_text == STEPS[0].help_text


@pytest.mark.parametrize("short", ["No", "NA", "ना", "7"])
def test_short_answers_count_after_the_first_question(short):
    answers = {step.key: short for step in STEPS} | {"issue_summary": "The app crashed"}
    step = ask(IntakeService(), answers)
    assert step.is_complete
    assert f"Urgency and risk: {short}." in step.transcript
